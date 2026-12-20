import { parsePlaces, type PlaceData } from '../features/placeSigns'

// Place names for the place-name signs (#194, ADR 0049) come from the public OpenStreetMap Overpass
// service. Only a coarse grid of map cells along the route is sent (see placeQuery), never the GPX file.
export const OVERPASS_URL = 'https://overpass-api.de/api/interpreter'
export const PLACE_QUERY_TIMEOUT_MS = 90_000
const MAX_RESPONSE_BYTES = 20_000_000

// Answers per query text for this program run: preparing the same route again sends no new request.
const cache = new Map<string, PlaceData>()

export async function loadPlaces(query: string, signal?: AbortSignal): Promise<PlaceData> {
  const cached = cache.get(query)
  if (cached) return cached
  const timeout = AbortSignal.timeout(PLACE_QUERY_TIMEOUT_MS)
  const response = await fetch(OVERPASS_URL, {
    method: 'POST', body: new URLSearchParams({ data: query }),
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    referrerPolicy: 'no-referrer', credentials: 'omit',
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  if (!response.ok) throw new Error(`Ortsdienst antwortet mit ${response.status}.`)
  const text = await response.text()
  if (text.length > MAX_RESPONSE_BYTES) throw new Error('Antwort des Ortsdienstes ist zu groß.')
  const data = parsePlaces(JSON.parse(text))
  cache.set(query, data)
  return data
}

/** Tests only: forget cached answers. */
export function clearPlaceCache() { cache.clear() }
