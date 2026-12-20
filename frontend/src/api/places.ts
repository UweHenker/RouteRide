import { apiFetch } from './request'
import { parsePlaces, type PlaceArea, type PlaceData } from '../features/placeSigns'

// Place names for the place-name signs (#194) come from OpenStreetMap through the RouteRide backend
// (ADR 0050): it identifies itself, falls back to further Overpass servers and keeps answers on disk.
// Only the coarse grid boxes of placeArea are sent, never the GPX file.
// The backend tries up to three servers with 45 s each.
export const PLACE_LOOKUP_TIMEOUT_MS = 150_000

// Answers per area for this page: preparing the same route again asks the backend no second time.
const cache = new Map<string, PlaceData>()

export async function loadPlaces(area: PlaceArea, signal?: AbortSignal): Promise<PlaceData> {
  const key = `${area.boxes}|${area.centre}`
  const cached = cache.get(key)
  if (cached) return cached
  const timeout = AbortSignal.timeout(PLACE_LOOKUP_TIMEOUT_MS)
  const response = await apiFetch('/api/v1/places?' + new URLSearchParams({ boxes: area.boxes, centre: area.centre }),
    { signal: signal ? AbortSignal.any([signal, timeout]) : timeout })
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail = typeof body === 'object' && body !== null ? (body as { detail?: { message?: unknown } }).detail : undefined
    throw new Error(typeof detail?.message === 'string' ? detail.message : `Ortsdienst antwortet mit ${response.status}.`)
  }
  const data = parsePlaces(await response.json())
  cache.set(key, data)
  return data
}

/** Tests only: forget cached answers. */
export function clearPlaceCache() { cache.clear() }
