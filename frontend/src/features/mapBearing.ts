import type { RouteProfileData } from '../api/routes'

// Heading-up live map (#167). The direction of travel comes from the route itself, not from noisy
// positions: the bearing from the current route point to the point HEADING_AHEAD_M further on.
export const HEADING_AHEAD_M = 40
// The map turns at most this fast, so it does not jump in bends and hairpins. After the test ride of
// 19 Dec 2026 lowered to 30 % of the first 30 deg/s, which felt too hasty (#167).
export const MAX_TURN_DEG_PER_S = 9
// Below this chord length (e.g. a route of a few metres) there is no meaningful direction.
const MIN_CHORD_M = 1

interface RoutePoint { distance_m: number; latitude_deg: number; longitude_deg: number }

function routePoints(profile: RouteProfileData): RoutePoint[] {
  return profile.segments.flatMap(segment => segment.points.map(point => ({
    distance_m: segment.offset_m + point.distance_m,
    latitude_deg: point.latitude_deg, longitude_deg: point.longitude_deg,
  })))
}

function pointAt(points: RoutePoint[], distance_m: number): RoutePoint {
  if (distance_m <= points[0].distance_m) return points[0]
  for (let i = 1; i < points.length; i++) {
    const next = points[i]
    if (distance_m <= next.distance_m) {
      const previous = points[i - 1]
      const span = next.distance_m - previous.distance_m
      const t = span > 0 ? (distance_m - previous.distance_m) / span : 1
      // Interpolate across the antimeridian along the shorter way.
      const deltaLongitude = ((next.longitude_deg - previous.longitude_deg + 540) % 360) - 180
      return { distance_m, latitude_deg: previous.latitude_deg + t * (next.latitude_deg - previous.latitude_deg),
        longitude_deg: previous.longitude_deg + t * deltaLongitude }
    }
  }
  return points[points.length - 1]
}

const radians = (degrees: number) => degrees * Math.PI / 180

/** Initial great-circle bearing from a to b in degrees, 0 = north, clockwise, in [0, 360). */
export function bearingDeg(a: { latitude_deg: number; longitude_deg: number },
  b: { latitude_deg: number; longitude_deg: number }): number {
  const phi1 = radians(a.latitude_deg)
  const phi2 = radians(b.latitude_deg)
  const deltaLambda = radians(b.longitude_deg - a.longitude_deg)
  const y = Math.sin(deltaLambda) * Math.cos(phi2)
  const x = Math.cos(phi1) * Math.sin(phi2) - Math.sin(phi1) * Math.cos(phi2) * Math.cos(deltaLambda)
  return (Math.atan2(y, x) * 180 / Math.PI + 360) % 360
}

/** Direction of travel at a route distance, or null if the route has no direction there. */
export function routeBearing(profile: RouteProfileData, distance_m: number,
  ahead_m = HEADING_AHEAD_M): number | null {
  const points = routePoints(profile)
  if (points.length < 2 || !Number.isFinite(distance_m)) return null
  const end = points[points.length - 1].distance_m
  // Near the finish the look-ahead runs out: use the last ahead_m of the route instead.
  const from = Math.max(points[0].distance_m, Math.min(distance_m, end - ahead_m))
  const to = Math.min(end, from + ahead_m)
  if (to - from < MIN_CHORD_M) return null
  return bearingDeg(pointAt(points, from), pointAt(points, to))
}

/**
 * Turn an unwrapped angle toward a target bearing along the shorter way, at most maxRate degrees per
 * second. The result stays continuous (e.g. 350 -> 370 instead of 10), so a CSS transition never spins
 * the long way round.
 */
export function turnToward(current_deg: number, target_deg: number, dt_s: number,
  maxRate_deg_s = MAX_TURN_DEG_PER_S): number {
  const difference = ((target_deg - current_deg) % 360 + 540) % 360 - 180
  const limit = Math.max(0, dt_s) * maxRate_deg_s
  return current_deg + Math.max(-limit, Math.min(limit, difference))
}
