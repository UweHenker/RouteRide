import type { RouteProfileData } from '../api/routes'

// Place-name signs when the ride enters a town or village (#194, ADR 0049). Pure functions without
// React or network: build the OpenStreetMap (Overpass) query from a coarse grid around the route,
// validate the untrusted answer and find where the route enters each place.

/** Every place that has a place-name sign in the real world, however small (#194). */
export const PLACE_KINDS = ['city', 'town', 'village', 'hamlet'] as const
export type PlaceKind = typeof PLACE_KINDS[number]

/**
 * Most places are mapped only as a point at their centre. Without an outline the place begins this
 * far from that point; the values follow the usual extent of the built-up area per place kind.
 */
export const PLACE_RADIUS_M: Record<PlaceKind, number> = { hamlet: 250, village: 600, town: 1_500, city: 3_500 }
/** The route is checked at least every this many metres, so small hamlets are not skipped. */
export const SAMPLE_STEP_M = 25
/** Leaving a place for less than this route distance (e.g. along its edge) does not show its sign again. */
export const REENTRY_GAP_M = 300
/** Grid of the query in degrees: only cells along the route are requested, not the GPX track. */
export const QUERY_CELL_DEG = 0.1
/** Places further north/south are not on Mercator maps and are not queried (see mapGeometry). */
const MAX_QUERY_LATITUDE = 85
const MAX_ELEMENTS = 50_000
const MAX_NAME_LENGTH = 80
const EARTH_RADIUS_M = 6_371_008.8

export interface Place {
  name: string
  kind: PlaceKind
  latitude_deg: number
  longitude_deg: number
  /** Closed outline [lat, lon] where the place is mapped as an area. */
  outline?: [number, number][]
}
/** Installed OpenStreetMap data answered the request (#225, ADR 0056); null for the online servers. */
export interface OfflineSource { date: string; license: string }
export interface PlaceData { places: Place[]; country: string | null; offline?: OfflineSource | null }
export interface PlaceEntry { distance_m: number; name: string }

interface RoutePoint { distance_m: number; latitude_deg: number; longitude_deg: number }

const radians = (degrees: number) => degrees * Math.PI / 180

export function distanceM(a: { latitude_deg: number; longitude_deg: number },
  b: { latitude_deg: number; longitude_deg: number }): number {
  const dPhi = radians(b.latitude_deg - a.latitude_deg)
  const dLambda = radians(((b.longitude_deg - a.longitude_deg + 540) % 360) - 180)
  const h = Math.sin(dPhi / 2) ** 2
    + Math.cos(radians(a.latitude_deg)) * Math.cos(radians(b.latitude_deg)) * Math.sin(dLambda / 2) ** 2
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(h)))
}

/** Route points every SAMPLE_STEP_M at most, with distances along the whole route. */
export function samplePoints(profile: RouteProfileData, step_m = SAMPLE_STEP_M): RoutePoint[] {
  const result: RoutePoint[] = []
  for (const segment of profile.segments) {
    segment.points.forEach((point, index) => {
      const here = { distance_m: segment.offset_m + point.distance_m, latitude_deg: point.latitude_deg,
        longitude_deg: point.longitude_deg }
      const previous = index > 0 ? segment.points[index - 1] : null
      if (previous) {
        const span = point.distance_m - previous.distance_m
        const steps = Math.ceil(span / step_m)
        const deltaLongitude = ((point.longitude_deg - previous.longitude_deg + 540) % 360) - 180
        for (let k = 1; k < steps; k++) {
          const t = k / steps
          result.push({ distance_m: segment.offset_m + previous.distance_m + t * span,
            latitude_deg: previous.latitude_deg + t * (point.latitude_deg - previous.latitude_deg),
            longitude_deg: previous.longitude_deg + t * deltaLongitude })
        }
      }
      result.push(here)
    })
  }
  return result
}

/** Coarse map area for the place lookup: grid boxes "s,w,n,e" joined by ";" and the start-cell centre. */
export interface PlaceArea { boxes: string; centre: string }

/**
 * Grid boxes for all places along the route and the country at the route start (ADR 0049/0050).
 * Cells next to the route are included so that a large place whose centre lies in a neighbouring cell
 * is found. The backend builds the Overpass query from these boxes. Returns null for routes without
 * points or in polar regions.
 */
export function placeArea(profile: RouteProfileData): PlaceArea | null {
  const points = samplePoints(profile, 1_000)
  if (!points.length || points.some(p => Math.abs(p.latitude_deg) > MAX_QUERY_LATITUDE)) return null
  const rows = new Map<number, Set<number>>()
  for (const point of points) {
    const row = Math.floor(point.latitude_deg / QUERY_CELL_DEG)
    const column = Math.floor((((point.longitude_deg + 540) % 360) - 180) / QUERY_CELL_DEG)
    for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
      const set = rows.get(row + dr) ?? new Set<number>()
      set.add(column + dc)
      rows.set(row + dr, set)
    }
  }
  // Contiguous cells per row become one run; identical runs in consecutive rows become one box.
  const lowestColumn = Math.floor(-180 / QUERY_CELL_DEG)
  const highestColumn = Math.ceil(180 / QUERY_CELL_DEG) - 1
  const open = new Map<string, { south: number; north: number; west: number; east: number }>()
  const done: { south: number; north: number; west: number; east: number }[] = []
  for (const row of [...rows.keys()].sort((a, b) => a - b)) {
    const columns = [...rows.get(row)!].map(c => Math.max(lowestColumn, Math.min(highestColumn, c)))
      .sort((a, b) => a - b)
    const runs: [number, number][] = []
    for (const column of columns) {
      const last = runs[runs.length - 1]
      if (last && column <= last[1] + 1) last[1] = Math.max(last[1], column)
      else runs.push([column, column])
    }
    const keys = new Set(runs.map(([west, east]) => `${west}:${east}`))
    for (const [key, box] of open) if (!keys.has(key) || box.north !== row) { done.push(box); open.delete(key) }
    for (const [west, east] of runs) {
      const key = `${west}:${east}`
      const box = open.get(key)
      if (box) box.north = row + 1
      else open.set(key, { south: row, north: row + 1, west, east: east + 1 })
    }
  }
  done.push(...open.values())
  const coordinate = (cell: number) => (cell * QUERY_CELL_DEG).toFixed(1)
  const boxes = done.map(b => `${coordinate(b.south)},${coordinate(b.west)},${coordinate(b.north)},${coordinate(b.east)}`)
  // The country is looked up at the centre of the start cell, not at an exact route point.
  const startRow = Math.floor(points[0].latitude_deg / QUERY_CELL_DEG)
  const startColumn = Math.floor((((points[0].longitude_deg + 540) % 360) - 180) / QUERY_CELL_DEG)
  return { boxes: boxes.join(';'),
    centre: `${((startRow + 0.5) * QUERY_CELL_DEG).toFixed(2)},${((startColumn + 0.5) * QUERY_CELL_DEG).toFixed(2)}` }
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const latitude = (value: unknown): value is number => finite(value) && Math.abs(value) <= 90
const longitude = (value: unknown): value is number => finite(value) && Math.abs(value) <= 180

function placeName(tags: Record<string, unknown>): string | null {
  const name = typeof tags.name === 'string' ? tags.name.trim() : ''
  return name && name.length <= MAX_NAME_LENGTH ? name : null
}

/** Validate an Overpass JSON answer (untrusted). Unknown or malformed elements are skipped. */
export function parsePlaces(value: unknown): PlaceData {
  if (typeof value !== 'object' || value === null || !Array.isArray((value as { elements?: unknown }).elements))
    throw new Error('Ungültige Antwort des Ortsdienstes.')
  const elements = (value as { elements: unknown[] }).elements
  if (elements.length > MAX_ELEMENTS) throw new Error('Antwort des Ortsdienstes ist zu groß.')
  const places: Place[] = []
  let country: string | null = null
  for (const element of elements) {
    if (typeof element !== 'object' || element === null) continue
    const e = element as Record<string, unknown>
    const tags = typeof e.tags === 'object' && e.tags !== null ? e.tags as Record<string, unknown> : {}
    if (e.type === 'area') {
      const code = tags['ISO3166-1']
      if (country === null && typeof code === 'string' && /^[A-Z]{2}$/.test(code)) country = code
      continue
    }
    const kind = tags.place
    const name = placeName(tags)
    if (!name || typeof kind !== 'string' || !(PLACE_KINDS as readonly string[]).includes(kind)) continue
    if (e.type === 'node' && latitude(e.lat) && longitude(e.lon)) {
      places.push({ name, kind: kind as PlaceKind, latitude_deg: e.lat, longitude_deg: e.lon })
    } else if (e.type === 'way' && Array.isArray(e.geometry)) {
      const outline = e.geometry.filter((p: unknown): p is { lat: number; lon: number } =>
        typeof p === 'object' && p !== null && latitude((p as { lat?: unknown }).lat)
        && longitude((p as { lon?: unknown }).lon)).map(p => [p.lat, p.lon] as [number, number])
      const first = outline[0]
      const last = outline[outline.length - 1]
      // Only closed outlines describe an area.
      if (outline.length < 4 || first[0] !== last[0] || first[1] !== last[1]) continue
      const ring = outline.slice(0, -1)
      places.push({ name, kind: kind as PlaceKind, outline,
        latitude_deg: ring.reduce((sum, p) => sum + p[0], 0) / ring.length,
        longitude_deg: ring.reduce((sum, p) => sum + p[1], 0) / ring.length })
    }
  }
  return { places, country }
}

function insideOutline(point: RoutePoint, outline: [number, number][]): boolean {
  let inside = false
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
    const [yi, xi] = outline[i]
    const [yj, xj] = outline[j]
    if ((yi > point.latitude_deg) !== (yj > point.latitude_deg)
      && point.longitude_deg < (xj - xi) * (point.latitude_deg - yi) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

const INDEX_CELL_DEG = 0.1
const cellKey = (lat: number, lon: number) => `${Math.floor(lat / INDEX_CELL_DEG)}:${Math.floor(lon / INDEX_CELL_DEG)}`

/**
 * Route distances where the ride enters a place, in route order. A point belongs to the place whose
 * outline contains it, otherwise to the nearest place centre relative to its radius. A new entry is
 * reported when the place changes, unless the same place was left only briefly (REENTRY_GAP_M).
 */
export function placeEntries(profile: RouteProfileData, places: Place[]): PlaceEntry[] {
  if (!places.length) return []
  // Grid index: a radius of 3.5 km stays within the neighbouring 0.1° cells up to about 60° latitude;
  // outlines are put in every cell their bounds touch.
  const index = new Map<string, Place[]>()
  const add = (key: string, place: Place) => { const list = index.get(key) ?? []; list.push(place); index.set(key, list) }
  for (const place of places) {
    if (place.outline) {
      const lats = place.outline.map(p => p[0])
      const lons = place.outline.map(p => p[1])
      for (let r = Math.floor(Math.min(...lats) / INDEX_CELL_DEG); r <= Math.floor(Math.max(...lats) / INDEX_CELL_DEG); r++)
        for (let c = Math.floor(Math.min(...lons) / INDEX_CELL_DEG); c <= Math.floor(Math.max(...lons) / INDEX_CELL_DEG); c++)
          add(`${r}:${c}`, place)
    } else {
      add(cellKey(place.latitude_deg, place.longitude_deg), place)
    }
  }
  const entries: PlaceEntry[] = []
  const lastSeen = new Map<string, number>()
  let current: string | null = null
  for (const point of samplePoints(profile)) {
    const row = Math.floor(point.latitude_deg / INDEX_CELL_DEG)
    const column = Math.floor(point.longitude_deg / INDEX_CELL_DEG)
    let best: { name: string; score: number } | null = null
    const seen = new Set<Place>()
    for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
      for (const place of index.get(`${row + dr}:${column + dc}`) ?? []) {
        if (seen.has(place)) continue
        seen.add(place)
        let score: number | null
        if (place.outline) score = insideOutline(point, place.outline) ? 0 : null
        else {
          const relative = distanceM(point, place) / PLACE_RADIUS_M[place.kind]
          score = relative <= 1 ? relative : null
        }
        if (score !== null && (best === null || score < best.score)) best = { name: place.name, score }
      }
    }
    const name = best?.name ?? null
    if (name !== null && name !== current) {
      const previous = lastSeen.get(name)
      if (previous === undefined || point.distance_m - previous > REENTRY_GAP_M)
        entries.push({ distance_m: point.distance_m, name })
    }
    if (name !== null) lastSeen.set(name, point.distance_m)
    current = name
  }
  return entries
}

/**
 * Live positions jump at most a few dozen metres between frames. A larger jump (reload, a resumed ride,
 * data that was stale for a while) is a new starting point and shows no sign for the skipped places.
 */
export const MAX_FRAME_STEP_M = 300

/** The last place entered between two consecutive live distances, if any. */
export function crossedEntry<E extends { distance_m: number }>(entries: E[], from_m: number, to_m: number): E | null {
  if (!(to_m > from_m) || to_m - from_m > MAX_FRAME_STEP_M) return null
  let found: E | null = null
  for (const entry of entries) if (entry.distance_m > from_m && entry.distance_m <= to_m) found = entry
  return found
}

/** Every place entered on the way from from_m (exclusive) to to_m (inclusive), in route order (#219). */
export function passedEntries<E extends { distance_m: number }>(entries: E[], from_m: number, to_m: number): E[] {
  return to_m > from_m ? entries.filter(entry => entry.distance_m > from_m && entry.distance_m <= to_m) : []
}

/** How long a sign stays visible after entering the place (#194). */
export const SIGN_VISIBLE_MS = 10_000

export interface SignStyle { background: string; frame: string; text: string; label: string }
/**
 * National place-name signs. Germany: Zeichen 310, traffic yellow with black frame and black lettering.
 * Countries without their own style here show the German sign.
 */
export const SIGN_STYLES: Record<string, SignStyle> = {
  DE: { background: '#f9d100', frame: '#111', text: '#111', label: 'Ortstafel Deutschland' },
  FR: { background: '#fff', frame: '#c8102e', text: '#111', label: 'Ortstafel Frankreich' },
  CH: { background: '#1f5aa6', frame: '#fff', text: '#fff', label: 'Ortstafel Schweiz' },
  NL: { background: '#1f4e9c', frame: '#fff', text: '#fff', label: 'Ortstafel Niederlande' },
}
export function signStyle(country: string | null): SignStyle {
  return (country && SIGN_STYLES[country]) || SIGN_STYLES.DE
}
