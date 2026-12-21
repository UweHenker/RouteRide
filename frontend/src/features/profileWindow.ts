import type { RouteProfileData } from '../api/routes'
import type { Coordinate } from './mapGeometry'

/** Read-only views of the training profile for the cockpit (#205, ADR 0051). Nothing here reaches the
 * trainer load: it only shows the smoothed profile values the backend already delivered. */
export const PREVIEW_SPAN_M = 1000
export const AHEAD_SPAN_M = 250

export interface ProfileRange { from_m: number; to_m: number }

/** The next kilometre from the position; near the finish and on short routes the last kilometre. */
export function previewRange(length_m: number, distance_m: number, span_m = PREVIEW_SPAN_M): ProfileRange {
  const length = Math.max(0, length_m)
  if (length <= span_m) return { from_m: 0, to_m: length }
  const position = Math.min(length, Math.max(0, distance_m))
  const from = Math.min(position, length - span_m)
  return { from_m: from, to_m: from + span_m }
}

interface Sample { distance_m: number; elevation_m: number | null }

function samples(profile: RouteProfileData): Sample[] {
  return profile.segments.flatMap(segment => segment.points.map(point => ({
    distance_m: segment.offset_m + point.distance_m, elevation_m: point.elevation_m })))
}

/** Profile elevation at a route distance; null where the GPX has no height. */
export function elevationAt(profile: RouteProfileData, distance_m: number): number | null {
  const all = samples(profile)
  if (!all.length) return null
  const index = all.findIndex(sample => sample.distance_m >= distance_m)
  if (index === -1) return all[all.length - 1].elevation_m
  if (index === 0) return all[0].elevation_m
  const left = all[index - 1], right = all[index]
  if (left.elevation_m === null || right.elevation_m === null) return null
  const span = right.distance_m - left.distance_m
  if (span <= 0) return right.elevation_m
  return left.elevation_m + (right.elevation_m - left.elevation_m) * (distance_m - left.distance_m) / span
}

export interface AheadSummary {
  /** Covered distance of this look-ahead; shorter than asked near the finish. */
  span_m: number
  grade_pct: number | null
  ascent_m: number | null
  descent_m: number | null
}

/** Average grade and height metres on the next `span_m` of the profile. */
export function aheadSummary(profile: RouteProfileData, distance_m: number, span_m: number): AheadSummary {
  const from = Math.min(profile.distance_m, Math.max(0, distance_m))
  const to = Math.min(profile.distance_m, from + span_m)
  const span = to - from
  const start = elevationAt(profile, from), end = elevationAt(profile, to)
  const inner = samples(profile).filter(sample => sample.distance_m > from && sample.distance_m < to)
  const heights = [start, ...inner.map(sample => sample.elevation_m), end]
  if (span <= 0 || heights.some(height => height === null)) {
    return { span_m: span, grade_pct: null, ascent_m: null, descent_m: null }
  }
  let ascent = 0, descent = 0
  for (let i = 1; i < heights.length; i += 1) {
    const step = (heights[i] as number) - (heights[i - 1] as number)
    if (step > 0) ascent += step; else descent -= step
  }
  return { span_m: span, grade_pct: ((end as number) - (start as number)) / span * 100, ascent_m: ascent, descent_m: descent }
}

export type GradeClass = 'descent' | 'flat' | 'climb' | 'steep'
/** Thresholds of the preview colouring, in percent of the smoothed grade. */
export const CLIMB_GRADE_PCT = 3
export const STEEP_GRADE_PCT = 6
export function gradeClass(grade_pct: number | null): GradeClass | null {
  if (grade_pct === null || !Number.isFinite(grade_pct)) return null
  if (grade_pct >= STEEP_GRADE_PCT) return 'steep'
  if (grade_pct >= CLIMB_GRADE_PCT) return 'climb'
  if (grade_pct <= -CLIMB_GRADE_PCT) return 'descent'
  return 'flat'
}

/** Map coordinates of the ridden part, per route segment, ending exactly at `distance_m`. */
export function riddenCoordinates(profile: RouteProfileData, segments: { coordinates: Coordinate[] }[], distance_m: number): Coordinate[][] {
  const result: Coordinate[][] = []
  profile.segments.forEach((segment, s) => {
    const coordinates = segments[s]?.coordinates ?? []
    const line: Coordinate[] = []
    for (let i = 0; i < segment.points.length && i < coordinates.length; i += 1) {
      const at = segment.offset_m + segment.points[i].distance_m
      if (at <= distance_m) { line.push(coordinates[i]); continue }
      if (i > 0 && !segment.points[i].break_before) {
        const before = segment.offset_m + segment.points[i - 1].distance_m
        const fraction = (distance_m - before) / (at - before)
        const [a, b] = [coordinates[i - 1], coordinates[i]]
        if (fraction > 0) line.push([a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction])
      }
      break
    }
    if (line.length > 1) result.push(line)
  })
  return result
}
