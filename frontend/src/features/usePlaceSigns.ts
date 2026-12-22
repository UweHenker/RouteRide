import { useEffect, useMemo, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { loadPlaces, loadSignposts, reportPlaceSignEvent, type PlaceSignEvent, type SignKind } from '../api/places'
import { crossedEntry, MAX_FRAME_STEP_M, passedEntries, placeArea, placeEntries, SIGN_VISIBLE_MS,
  type OfflineSource, type PlaceArea, type PlaceEntry } from './placeSigns'
import { signpostEntries, type SignpostEntry } from './signposts'

export type PlaceDataStatus = 'unavailable' | 'loading' | 'ready' | 'failed'
export interface ShownSign { name: string; country: string | null; key: number }
export interface ShownSignpost { entry: SignpostEntry; key: number }

interface Built<E> { entries: E[]; count: number; country: string | null; offline?: OfflineSource | null }

/** #225: after a failed lookup the data are asked again by themselves, then every 5 min. */
export const RETRY_DELAYS_MS = [30_000, 60_000, 120_000, 300_000] as const
export const retryDelayMs = (failures: number) => RETRY_DELAYS_MS[Math.min(Math.max(failures, 1), RETRY_DELAYS_MS.length) - 1]
type Entry = { distance_m: number }

/** Place-name reports keep their #219 form; signpost reports name their kind (ADR 0055). */
function report(kind: SignKind, event: PlaceSignEvent) {
  reportPlaceSignEvent(kind === 'signpost' ? { ...event, kind } : event)
}

/**
 * Load map data along the route once per profile and find the route positions of its signs
 * (place entries #194, signposts ADR 0055). The log shows whether data arrived and where along
 * the route a sign is expected (#219).
 */
function useRouteEntries<D, E extends Entry>(profile: RouteProfileData | null, kind: SignKind,
  load: (area: PlaceArea, signal: AbortSignal) => Promise<D>, build: (profile: RouteProfileData, data: D) => Built<E>) {
  const area = useMemo(() => profile ? placeArea(profile) : null, [profile])
  const query = area ? `${area.boxes}|${area.centre}` : null
  const [result, setResult] = useState<{ query: string } & Built<E> | null>(null)
  const [failed, setFailed] = useState<{ query: string; message: string; failures: number } | null>(null)
  const [attempt, setAttempt] = useState(0)
  const none = useMemo<E[]>(() => [], [])
  useEffect(() => {
    if (!area || !query || !profile) return
    const controller = new AbortController()
    load(area, controller.signal).then(data => {
      if (controller.signal.aborted) return
      const built = build(profile, data)
      setResult({ query, ...built })
      report(kind, { event: 'data', places: built.count, entries: built.entries.length,
        entries_m: built.entries.map(entry => entry.distance_m), country: built.country })
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return
      const message = error instanceof Error ? error.message : String(error)
      setFailed(previous => ({ query, message, failures: previous?.query === query ? previous.failures + 1 : 1 }))
      report(kind, { event: 'data_failed', message })
    })
    return () => controller.abort()
  }, [area, query, profile, attempt, kind, load, build])
  const ready = query !== null && result?.query === query ? result : null
  const status: PlaceDataStatus = !query ? 'unavailable' : ready ? 'ready' : failed?.query === query ? 'failed' : 'loading'
  // #225: ask again by itself after a failure (public servers are often briefly overloaded).
  const failures = status === 'failed' ? failed!.failures : 0
  useEffect(() => {
    if (failures === 0) return
    const timer = window.setTimeout(() => setAttempt(value => value + 1), retryDelayMs(failures))
    return () => window.clearTimeout(timer)
  }, [failures, query])
  return { status, entries: ready?.entries ?? none, country: ready?.country ?? null, offline: ready?.offline ?? null,
    error: status === 'failed' ? failed!.message : null,
    retryInS: failures ? Math.round(retryDelayMs(failures) / 1000) : null,
    retry: () => { setAttempt(value => value + 1) } }
}

const buildPlaces = (profile: RouteProfileData, data: Awaited<ReturnType<typeof loadPlaces>>): Built<PlaceEntry> =>
  ({ entries: placeEntries(profile, data.places), count: data.places.length, country: data.country, offline: data.offline ?? null })
const buildSignposts = (profile: RouteProfileData, data: Awaited<ReturnType<typeof loadSignposts>>): Built<SignpostEntry> =>
  ({ entries: signpostEntries(profile, data), count: data.length, country: null })

/** Load the places along the route once per profile and find where the route enters them (#194). */
export function usePlaceEntries(profile: RouteProfileData | null) {
  return useRouteEntries(profile, 'place', loadPlaces, buildPlaces)
}

/** Load the signposted roads along the route once per profile and find the junctions it follows (ADR 0055). */
export function useSignpostEntries(profile: RouteProfileData | null) {
  return useRouteEntries(profile, 'signpost', loadSignposts, buildSignposts)
}

/**
 * The entry just reached, for SIGN_VISIBLE_MS. distance_m is undefined while the live data are
 * stale; the next fresh position is then a new starting point and shows no sign.
 *
 * Every entry that is passed without a sign is written to the log with its reason (#219): a position
 * jump over MAX_FRAME_STEP_M, stale live data, or data that arrived only after the entry.
 */
function useEntrySign<E extends Entry>(entries: E[], distance_m: number | undefined, kind: SignKind): { entry: E; key: number } | null {
  const previous = useRef<number | null>(null)
  // Last fresh position, kept across stale data, and the position from which entries without data count.
  const lastFresh = useRef<number | null>(null)
  const waitingSince = useRef<number | null>(null)
  const counter = useRef(0)
  const [sign, setSign] = useState<{ entry: E; key: number } | null>(null)
  useEffect(() => {
    if (entries.length === 0) { waitingSince.current = lastFresh.current; return }
    const since = waitingSince.current
    const now = lastFresh.current
    waitingSince.current = null
    if (since === null || now === null) return
    for (const entry of passedEntries(entries, since, now))
      report(kind, { event: 'missed', reason: 'data_late', entry_m: entry.distance_m, position_m: now, from_m: since })
  }, [entries, kind])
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
        report(kind, { event: 'missed', reason: 'stale', entry_m: entry.distance_m, position_m: distance_m, from_m: before })
      return
    }
    if (distance_m - from > MAX_FRAME_STEP_M) {
      for (const entry of passedEntries(entries, from, distance_m))
        report(kind, { event: 'missed', reason: 'jump', entry_m: entry.distance_m, position_m: distance_m, from_m: from })
      return
    }
    const entry = crossedEntry(entries, from, distance_m)
    if (entry) {
      setSign({ entry, key: ++counter.current })
      report(kind, { event: 'shown', entry_m: entry.distance_m, position_m: distance_m })
    }
  }, [entries, kind, distance_m])
  useEffect(() => {
    if (!sign) return
    const timer = window.setTimeout(() => setSign(current => current?.key === sign.key ? null : current), SIGN_VISIBLE_MS)
    return () => window.clearTimeout(timer)
  }, [sign])
  return sign
}

/** The place-name sign of the place just entered (#194). */
export function usePlaceSign(entries: PlaceEntry[], country: string | null, distance_m: number | undefined): ShownSign | null {
  const sign = useEntrySign(entries, distance_m, 'place')
  return sign ? { name: sign.entry.name, country, key: sign.key } : null
}

/** The road signpost of the junction ahead, SIGNPOST_LEAD_M before it (ADR 0055). */
export function useSignpost(entries: SignpostEntry[], distance_m: number | undefined): ShownSignpost | null {
  return useEntrySign(entries, distance_m, 'signpost')
}
