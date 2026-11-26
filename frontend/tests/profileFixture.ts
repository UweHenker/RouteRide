import type { RouteProfileData } from '../src/api/routes'

export const profile: RouteProfileData = {
  distance_m: 100, ascent_m: 10, ascent_complete: true, smoothing_window_m: 50,
  preview_limited: false, segments: [{ track_index: 0, segment_index: 0, offset_m: 0,
    distance_m: 100, points: [
      { distance_m: 0, elevation_m: 101.25, grade_pct: 10, break_before: true },
      { distance_m: 100, elevation_m: 108.75, grade_pct: 10, break_before: false },
    ] }],
}
