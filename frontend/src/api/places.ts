import { apiFetch } from './request'
import { parsePlaces, type OfflineSource, type PlaceArea, type PlaceData } from '../features/placeSigns'
import { parseSignposts, type Signpost } from '../features/signposts'

// Place names for the place-name signs (#194) come from OpenStreetMap through the RouteRide backend
// (ADR 0050): it identifies itself, falls back to further Overpass servers and keeps answers on disk.
// Only the coarse grid boxes of placeArea are sent, never the GPX file. Routes in Germany and France
// are answered from OpenStreetMap data installed with RouteRide, without any request (ADR 0056).
// Otherwise the backend tries up to three servers with 45 s each.
export const PLACE_LOOKUP_TIMEOUT_MS = 150_000

// Answers per area for this page: preparing the same route again asks the backend no second time.
const cache = new Map<string, PlaceData>()

const signpostCache = new Map<string, Signpost[]>()

async function lookup(path: string, area: PlaceArea, signal: AbortSignal | undefined, service: string): Promise<unknown> {
  const timeout = AbortSignal.timeout(PLACE_LOOKUP_TIMEOUT_MS)
  const response = await apiFetch(path + '?' + new URLSearchParams({ boxes: area.boxes, centre: area.centre }),
    { signal: signal ? AbortSignal.any([signal, timeout]) : timeout })
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail = typeof body === 'object' && body !== null ? (body as { detail?: { message?: unknown } }).detail : undefined
    throw new Error(typeof detail?.message === 'string' ? detail.message : `${service} antwortet mit ${response.status}.`)
  }
  return response.json()
}

const DATE = /^\d{4}-\d{2}-\d{2}$/
/** The backend marks answers from the installed OpenStreetMap data (#225, ADR 0056). */
export function offlineSource(value: unknown): OfflineSource | null {
  const source = typeof value === 'object' && value !== null ? (value as { routeride_source?: unknown }).routeride_source : null
  if (typeof source !== 'object' || source === null) return null
  const { kind, date, license } = source as { kind?: unknown; date?: unknown; license?: unknown }
  return kind === 'offline' && typeof date === 'string' && DATE.test(date) && typeof license === 'string'
    ? { date, license: license.slice(0, 80) } : null
}

export async function loadPlaces(area: PlaceArea, signal?: AbortSignal): Promise<PlaceData> {
  const key = `${area.boxes}|${area.centre}`
  const cached = cache.get(key)
  if (cached) return cached
  const answer = await lookup('/api/v1/places', area, signal, 'Ortsdienst')
  const data = { ...parsePlaces(answer), offline: offlineSource(answer) }
  cache.set(key, data)
  return data
}

/** Roads with destination tags along the route for the road signposts (ADR 0055), same coarse boxes. */
export async function loadSignposts(area: PlaceArea, signal?: AbortSignal): Promise<Signpost[]> {
  const key = `${area.boxes}|${area.centre}`
  const cached = signpostCache.get(key)
  if (cached) return cached
  const data = parseSignposts(await lookup('/api/v1/signposts', area, signal, 'Kartendienst'))
  signpostCache.set(key, data)
  return data
}

/** Tests only: forget cached answers. */
export function clearPlaceCache() { cache.clear(); signpostCache.clear() }

/**
 * What the frontend did with the place data, for the local log file (#219, ADR 0053): data loaded or
 * failed, sign shown or missed. Only counts and metres along the route, never coordinates or place names.
 */
export type SignKind = 'place' | 'signpost'
type SignEvent =
  | { event: 'data'; places: number; entries: number; entries_m: number[]; country: string | null }
  | { event: 'data_failed'; message: string }
  | { event: 'shown'; entry_m: number; position_m: number }
  | { event: 'missed'; entry_m: number; position_m: number; from_m: number; reason: 'jump' | 'stale' | 'data_late' }
/** kind: place-name sign (#219) or road signpost (ADR 0055); missing means a place-name sign. */
export type PlaceSignEvent = SignEvent & { kind?: SignKind }

/** The backend accepts at most this many entry positions and messages of this length. */
export const MAX_LOGGED_ENTRIES = 200
export const MAX_LOGGED_MESSAGE_LENGTH = 300

const metres = (value: number) => Math.max(0, Math.round(value))

/** The report as the backend expects it: whole metres, bounded lists and texts. */
export function placeSignReport(report: PlaceSignEvent): Record<string, unknown> {
  switch (report.event) {
    case 'data': return { ...report, country: report.country ?? undefined,
      entries_m: report.entries_m.slice(0, MAX_LOGGED_ENTRIES).map(metres) }
    case 'data_failed': return { ...report, message: report.message.slice(0, MAX_LOGGED_MESSAGE_LENGTH) }
    case 'shown': return { ...report, entry_m: metres(report.entry_m), position_m: metres(report.position_m) }
    case 'missed': return { ...report, entry_m: metres(report.entry_m), position_m: metres(report.position_m),
      from_m: metres(report.from_m) }
  }
}

/** Fire and forget: a lost log entry must never disturb the ride, but it is not hidden either. */
export function reportPlaceSignEvent(report: PlaceSignEvent): void {
  apiFetch('/api/v1/places/events', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(placeSignReport(report)) })
    .then(response => { if (!response.ok) console.warn(`Ortsschild-Protokoll: Antwort ${response.status}`) })
    .catch((error: unknown) => console.warn('Ortsschild-Protokoll nicht geschrieben', error))
}
