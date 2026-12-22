import type { RouteProfileData } from '../api/routes'
import { distanceM, samplePoints } from './placeSigns'

// Road signposts (ADR 0055). Pure functions without React or network: validate the untrusted
// OpenStreetMap answer and find the junctions where the route turns onto a road whose
// destinations are tagged. In OpenStreetMap the destination of a signpost is tagged on the
// first way after the junction (destination, destination:forward, destination:backward), so the
// junction is the start of that way in its signposted direction.

/** The sign appears this far before the junction, like a real advance signpost. */
export const SIGNPOST_LEAD_M = 100
/** The route passes the junction within this distance of the junction node. */
export const JUNCTION_RADIUS_M = 20
/** Behind the junction the route must stay this close to the signposted way … */
export const FOLLOW_TOLERANCE_M = 15
/** … checked at these distances behind the junction (shortened for short ways). */
export const FOLLOW_CHECK_M = [30, 60] as const
/** Shortest signposted way that is checked at all. */
const MIN_WAY_M = 10
/** Route and way may differ this much in direction behind the junction. */
const MAX_HEADING_DIFFERENCE_DEG = 45
/** The same destinations are not shown again within this route distance (long roads in parts). */
export const REPEAT_GAP_M = 2_000
/** Direction of the route before and after the junction, for the arrow. */
const ARROW_SPAN_M = 40
const MAX_DESTINATIONS = 3
const MAX_TEXT_LENGTH = 40
const MAX_ELEMENTS = 50_000
const MAX_GEOMETRY_POINTS = 5_000
const ROUTE_SAMPLE_STEP_M = 10

export type SignpostArrow = 'straight' | 'half_left' | 'left' | 'half_right' | 'right'
type LatLon = [number, number]

/** One signposted direction: destinations on the way that leaves the junction. */
export interface Signpost {
  destinations: string[]
  refs: string[]
  motorway: boolean
  /** Way geometry starting at the junction, in signposted direction. */
  path: LatLon[]
}
export interface SignpostEntry {
  /** Route distance where the sign appears (SIGNPOST_LEAD_M before the junction). */
  distance_m: number
  junction_m: number
  destinations: string[]
  refs: string[]
  motorway: boolean
  arrow: SignpostArrow
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

function names(value: unknown): string[] {
  if (typeof value !== 'string') return []
  return value.split(';').map(part => part.trim()).filter(part => part && part.length <= MAX_TEXT_LENGTH)
    .slice(0, MAX_DESTINATIONS)
}

function geometry(value: unknown): LatLon[] | null {
  if (!Array.isArray(value) || value.length < 2 || value.length > MAX_GEOMETRY_POINTS) return null
  const points: LatLon[] = []
  for (const point of value) {
    if (typeof point !== 'object' || point === null) return null
    const { lat, lon } = point as { lat?: unknown; lon?: unknown }
    if (!finite(lat) || !finite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null
    points.push([lat, lon])
  }
  return points
}

/** Validate an Overpass answer with roads and their destination tags (untrusted). */
export function parseSignposts(value: unknown): Signpost[] {
  if (typeof value !== 'object' || value === null || !Array.isArray((value as { elements?: unknown }).elements))
    throw new Error('Ungültige Antwort des Kartendienstes.')
  const elements = (value as { elements: unknown[] }).elements
  if (elements.length > MAX_ELEMENTS) throw new Error('Antwort des Kartendienstes ist zu groß.')
  const signposts: Signpost[] = []
  for (const element of elements) {
    if (typeof element !== 'object' || element === null) continue
    const e = element as Record<string, unknown>
    if (e.type !== 'way' || typeof e.tags !== 'object' || e.tags === null) continue
    const tags = e.tags as Record<string, unknown>
    const path = geometry(e.geometry)
    if (!path || typeof tags.highway !== 'string') continue
    const motorway = /^motorway(_link)?$/.test(tags.highway)
      || (typeof tags['destination:symbol'] === 'string' && tags['destination:symbol'].split(';').includes('motorway'))
    const add = (destinations: string[], refs: string[], points: LatLon[]) => {
      if (destinations.length || refs.length) signposts.push({ destinations, refs, motorway, path: points })
    }
    // destination applies in way direction (documented for oneway=yes; also used that way otherwise).
    add(names(tags.destination), names(tags['destination:ref']), path)
    add(names(tags['destination:forward']), names(tags['destination:ref:forward']), path)
    add(names(tags['destination:backward']), names(tags['destination:ref:backward']), [...path].reverse())
  }
  return signposts.filter(signpost => signpost.destinations.length > 0)
}

const EARTH_RADIUS_M = 6_371_008.8
const radians = (degrees: number) => degrees * Math.PI / 180

/** Local metric coordinates around a reference latitude (short distances only). */
function local(point: LatLon, origin: LatLon): [number, number] {
  const x = radians(point[1] - origin[1]) * Math.cos(radians(origin[0])) * EARTH_RADIUS_M
  const y = radians(point[0] - origin[0]) * EARTH_RADIUS_M
  return [x, y]
}

/** Compass bearing in degrees (0 = north, 90 = east) from a to b. */
function bearing(a: LatLon, b: LatLon): number {
  const [x, y] = local(b, a)
  return (Math.atan2(x, y) * 180 / Math.PI + 360) % 360
}

const turn = (from: number, to: number) => ((to - from + 540) % 360) - 180

function pathLength(path: LatLon[]): number {
  let total = 0
  for (let i = 1; i < path.length; i++) total += distanceM(
    { latitude_deg: path[i - 1][0], longitude_deg: path[i - 1][1] },
    { latitude_deg: path[i][0], longitude_deg: path[i][1] })
  return total
}

/** The point at distance_m along the path. */
function alongPath(path: LatLon[], distance_m: number): LatLon {
  let left = distance_m
  for (let i = 1; i < path.length; i++) {
    const span = distanceM({ latitude_deg: path[i - 1][0], longitude_deg: path[i - 1][1] },
      { latitude_deg: path[i][0], longitude_deg: path[i][1] })
    if (left <= span && span > 0) {
      const t = left / span
      return [path[i - 1][0] + t * (path[i][0] - path[i - 1][0]), path[i - 1][1] + t * (path[i][1] - path[i - 1][1])]
    }
    left -= span
  }
  return path[path.length - 1]
}

/** Shortest distance in metres from a point to the path. */
function distanceToPath(point: LatLon, path: LatLon[]): number {
  let best = Infinity
  for (let i = 1; i < path.length; i++) {
    const [ax, ay] = local(path[i - 1], point)
    const [bx, by] = local(path[i], point)
    const dx = bx - ax
    const dy = by - ay
    const span = dx * dx + dy * dy
    const t = span > 0 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / span)) : 0
    best = Math.min(best, Math.hypot(ax + t * dx, ay + t * dy))
  }
  return best
}

interface RoutePoint { distance_m: number; at: LatLon }

/** The route point at a route distance (linear between samples), clamped to the route. */
function routeAt(points: RoutePoint[], distance_m: number): LatLon {
  if (distance_m <= points[0].distance_m) return points[0].at
  let low = 0
  let high = points.length - 1
  if (distance_m >= points[high].distance_m) return points[high].at
  while (high - low > 1) {
    const middle = (low + high) >> 1
    if (points[middle].distance_m <= distance_m) low = middle
    else high = middle
  }
  const a = points[low]
  const b = points[high]
  const t = (distance_m - a.distance_m) / (b.distance_m - a.distance_m || 1)
  return [a.at[0] + t * (b.at[0] - a.at[0]), a.at[1] + t * (b.at[1] - a.at[1])]
}

function arrowFor(turn_deg: number): SignpostArrow {
  const size = Math.abs(turn_deg)
  if (size < 30) return 'straight'
  if (size < 60) return turn_deg > 0 ? 'half_right' : 'half_left'
  return turn_deg > 0 ? 'right' : 'left'
}

/** Whether the route leaves the junction at junction_m along the signposted way. */
function follows(points: RoutePoint[], junction_m: number, signpost: Signpost, length_m: number): boolean {
  const junction = signpost.path[0]
  const checks = FOLLOW_CHECK_M.map(offset => Math.min(offset, length_m - 1)).filter(offset => offset >= MIN_WAY_M / 2)
  if (!checks.length) return false
  for (const offset of checks) {
    const ahead = routeAt(points, junction_m + offset)
    if (distanceToPath(ahead, signpost.path) > FOLLOW_TOLERANCE_M) return false
    const routeHeading = bearing(routeAt(points, junction_m), ahead)
    const wayHeading = bearing(junction, alongPath(signpost.path, offset))
    if (Math.abs(turn(wayHeading, routeHeading)) > MAX_HEADING_DIFFERENCE_DEG) return false
  }
  return true
}

const INDEX_CELL_DEG = 0.01
const cell = (lat: number, lon: number) => `${Math.floor(lat / INDEX_CELL_DEG)}:${Math.floor(lon / INDEX_CELL_DEG)}`

/**
 * Signposts the route follows, in route order. For each pass of the route at a signposted junction
 * (closest point within JUNCTION_RADIUS_M), the route must continue along the signposted way.
 * The same destinations are not repeated within REPEAT_GAP_M.
 */
export function signpostEntries(profile: RouteProfileData, signposts: Signpost[]): SignpostEntry[] {
  if (!signposts.length) return []
  const points: RoutePoint[] = samplePoints(profile, ROUTE_SAMPLE_STEP_M)
    .map(p => ({ distance_m: p.distance_m, at: [p.latitude_deg, p.longitude_deg] as LatLon }))
  if (points.length < 2) return []
  // Junctions within 0.01° cells; JUNCTION_RADIUS_M stays within the neighbouring cells.
  const index = new Map<string, { signpost: Signpost; length_m: number }[]>()
  for (const signpost of signposts) {
    const length_m = pathLength(signpost.path)
    if (length_m < MIN_WAY_M) continue
    const key = cell(signpost.path[0][0], signpost.path[0][1])
    const list = index.get(key) ?? []
    list.push({ signpost, length_m })
    index.set(key, list)
  }
  const found: SignpostEntry[] = []
  // Per signpost: the current pass (route points within the junction radius) and its closest point.
  const passes = new Map<Signpost, { distance_m: number; gap_m: number; last_m: number }>()
  const finish = (signpost: Signpost, pass: { distance_m: number }, length_m: number) => {
    if (!follows(points, pass.distance_m, signpost, length_m)) return
    const before = routeAt(points, pass.distance_m - ARROW_SPAN_M)
    const at = routeAt(points, pass.distance_m)
    const after = routeAt(points, pass.distance_m + ARROW_SPAN_M)
    found.push({ distance_m: Math.max(0, pass.distance_m - SIGNPOST_LEAD_M), junction_m: pass.distance_m,
      destinations: signpost.destinations, refs: signpost.refs, motorway: signpost.motorway,
      arrow: arrowFor(turn(bearing(before, at), bearing(at, after))) })
  }
  const lengths = new Map<Signpost, number>()
  for (const list of index.values()) for (const { signpost, length_m } of list) lengths.set(signpost, length_m)
  for (const point of points) {
    const row = Math.floor(point.at[0] / INDEX_CELL_DEG)
    const column = Math.floor(point.at[1] / INDEX_CELL_DEG)
    for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
      for (const { signpost } of index.get(`${row + dr}:${column + dc}`) ?? []) {
        const gap_m = distanceM({ latitude_deg: point.at[0], longitude_deg: point.at[1] },
          { latitude_deg: signpost.path[0][0], longitude_deg: signpost.path[0][1] })
        if (gap_m > JUNCTION_RADIUS_M) continue
        const pass = passes.get(signpost)
        if (pass && point.distance_m - pass.last_m <= ROUTE_SAMPLE_STEP_M * 2) {
          pass.last_m = point.distance_m
          if (gap_m < pass.gap_m) { pass.gap_m = gap_m; pass.distance_m = point.distance_m }
        } else {
          if (pass) finish(signpost, pass, lengths.get(signpost)!)
          passes.set(signpost, { distance_m: point.distance_m, gap_m, last_m: point.distance_m })
        }
      }
    }
  }
  for (const [signpost, pass] of passes) finish(signpost, pass, lengths.get(signpost)!)
  found.sort((a, b) => a.junction_m - b.junction_m)
  const lastShown = new Map<string, number>()
  return found.filter(entry => {
    const key = entry.destinations.join(';')
    const previous = lastShown.get(key)
    if (previous !== undefined && entry.junction_m - previous <= REPEAT_GAP_M) return false
    lastShown.set(key, entry.junction_m)
    return true
  })
}

export const ARROW_GLYPHS: Record<SignpostArrow, string> = {
  straight: '↑', half_left: '↖', left: '←', half_right: '↗', right: '→',
}
export const ARROW_LABELS: Record<SignpostArrow, string> = {
  straight: 'geradeaus', half_left: 'halb links', left: 'links', half_right: 'halb rechts', right: 'rechts',
}

export interface SignpostStyle { background: string; text: string; frame: string; label: string }
/**
 * National signposts. Germany: motorway destinations white on blue (Zeichen 430 ff.), other roads
 * black on yellow (Zeichen 415/418). Countries without their own style get a neutral white sign.
 */
export function signpostStyle(country: string | null, motorway: boolean): SignpostStyle {
  if (country === 'DE' || country === null) return motorway
    ? { background: '#1f5aa6', text: '#fff', frame: '#fff', label: 'Wegweiser Autobahn' }
    : { background: '#f9d100', text: '#111', frame: '#111', label: 'Wegweiser' }
  return { background: '#fff', text: '#111', frame: '#111', label: 'Wegweiser' }
}
