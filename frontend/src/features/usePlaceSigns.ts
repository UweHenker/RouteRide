import { useEffect, useMemo, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { loadPlaces } from '../api/places'
import { crossedEntry, placeArea, placeEntries, SIGN_VISIBLE_MS, type PlaceEntry } from './placeSigns'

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
      if (!controller.signal.aborted) setResult({ query, entries: placeEntries(profile, data.places), country: data.country })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setFailed({ query, message: error instanceof Error ? error.message : String(error) })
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
 */
export function usePlaceSign(entries: PlaceEntry[], country: string | null, distance_m: number | undefined): ShownSign | null {
  const previous = useRef<number | null>(null)
  const counter = useRef(0)
  const [sign, setSign] = useState<ShownSign | null>(null)
  useEffect(() => {
    if (distance_m === undefined) { previous.current = null; return }
    const from = previous.current
    previous.current = distance_m
    if (from === null) return
    const entry = crossedEntry(entries, from, distance_m)
    if (entry) setSign({ name: entry.name, country, key: ++counter.current })
  }, [entries, country, distance_m])
  useEffect(() => {
    if (!sign) return
    const timer = window.setTimeout(() => setSign(current => current?.key === sign.key ? null : current), SIGN_VISIBLE_MS)
    return () => window.clearTimeout(timer)
  }, [sign])
  return sign
}
