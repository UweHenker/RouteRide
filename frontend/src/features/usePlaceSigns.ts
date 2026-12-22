import { useEffect, useMemo, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { loadPlaces, reportPlaceSignEvent } from '../api/places'
import { crossedEntry, MAX_FRAME_STEP_M, passedEntries, placeArea, placeEntries, SIGN_VISIBLE_MS,
  type PlaceEntry } from './placeSigns'

const NO_ENTRIES: PlaceEntry[] = []
export type PlaceDataStatus = 'unavailable' | 'loading' | 'ready' | 'failed'
export interface ShownSign { name: string; country: string | null; key: number }

/** Load the places along the route once per profile and find where the route enters them (#194). */
export function usePlaceEntries(profile: RouteProfileData | null) {
  const area = useMemo(() => profile ? placeArea(profile) : null, [profile])
  const query = area ? `${area.boxes}|${area.centre}` : null
  const [result, setResult] = useState<{ query: string; entries: PlaceEntry[]; country: string | null } | null>(null)
  const [failed, setFailed] = useState<{ query: string; message: string } | null>(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!area || !query || !profile) return
    const controller = new AbortController()
    loadPlaces(area, controller.signal).then(data => {
      if (controller.signal.aborted) return
      const entries = placeEntries(profile, data.places)
      setResult({ query, entries, country: data.country })
      // #219: the log shows whether data arrived and where along the route a sign is expected.
      reportPlaceSignEvent({ event: 'data', places: data.places.length, entries: entries.length,
        entries_m: entries.map(entry => entry.distance_m), country: data.country })
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return
      const message = error instanceof Error ? error.message : String(error)
      setFailed({ query, message })
      reportPlaceSignEvent({ event: 'data_failed', message })
    })
    return () => controller.abort()
  }, [area, query, profile, attempt])
  const ready = query !== null && result?.query === query ? result : null
  const status: PlaceDataStatus = !query ? 'unavailable' : ready ? 'ready' : failed?.query === query ? 'failed' : 'loading'
  return { status, entries: ready?.entries ?? NO_ENTRIES, country: ready?.country ?? null,
    error: status === 'failed' ? failed!.message : null,
    retry: () => { setFailed(null); setAttempt(value => value + 1) } }
}

/**
 * The sign of the place just entered, for SIGN_VISIBLE_MS. distance_m is undefined while the live data
 * are stale; the next fresh position is then a new starting point and shows no sign.
 *
 * Every entry that is passed without a sign is written to the log with its reason (#219): a position
 * jump over MAX_FRAME_STEP_M, stale live data, or place data that arrived only after the entry.
 */
export function usePlaceSign(entries: PlaceEntry[], country: string | null, distance_m: number | undefined): ShownSign | null {
  const previous = useRef<number | null>(null)
  // Last fresh position, kept across stale data, and the position from which entries without data count.
  const lastFresh = useRef<number | null>(null)
  const waitingSince = useRef<number | null>(null)
  const counter = useRef(0)
  const [sign, setSign] = useState<ShownSign | null>(null)
  useEffect(() => {
    if (entries.length === 0) { waitingSince.current = lastFresh.current; return }
    const since = waitingSince.current
    const now = lastFresh.current
    waitingSince.current = null
    if (since === null || now === null) return
    for (const entry of passedEntries(entries, since, now))
      reportPlaceSignEvent({ event: 'missed', reason: 'data_late', entry_m: entry.distance_m, position_m: now, from_m: since })
  }, [entries])
  useEffect(() => {
    if (distance_m === undefined) { previous.current = null; return }
    const from = previous.current
    const before = lastFresh.current
    previous.current = distance_m
    lastFresh.current = distance_m
    if (waitingSince.current === null && entries.length === 0) waitingSince.current = distance_m
    if (from === null) {
      // Back from stale data: entries passed meanwhile get no sign.
      if (before !== null) for (const entry of passedEntries(entries, before, distance_m))
        reportPlaceSignEvent({ event: 'missed', reason: 'stale', entry_m: entry.distance_m, position_m: distance_m, from_m: before })
      return
    }
    if (distance_m - from > MAX_FRAME_STEP_M) {
      for (const entry of passedEntries(entries, from, distance_m))
        reportPlaceSignEvent({ event: 'missed', reason: 'jump', entry_m: entry.distance_m, position_m: distance_m, from_m: from })
      return
    }
    const entry = crossedEntry(entries, from, distance_m)
    if (entry) {
      setSign({ name: entry.name, country, key: ++counter.current })
      reportPlaceSignEvent({ event: 'shown', entry_m: entry.distance_m, position_m: distance_m })
    }
  }, [entries, country, distance_m])
  useEffect(() => {
    if (!sign) return
    const timer = window.setTimeout(() => setSign(current => current?.key === sign.key ? null : current), SIGN_VISIBLE_MS)
    return () => window.clearTimeout(timer)
  }, [sign])
  return sign
}
