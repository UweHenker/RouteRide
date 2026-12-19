import { describe, expect, it } from 'vitest'
import { bearingDeg, HEADING_AHEAD_M, MAX_TURN_DEG_PER_S, routeBearing, turnToward } from '../src/features/mapBearing'
import type { RouteProfileData } from '../src/api/routes'

// Metres per degree of latitude (and of longitude at the equator) on the WGS84 mean sphere.
const M_PER_DEG = 111_195
function route(points: [number, number][], offsets: number[] = [0]): RouteProfileData {
  // Straight pieces with exact distances; a single segment unless offsets split it.
  let distance = 0
  const withDistance = points.map((point, index) => {
    if (index) distance += Math.hypot(point[0] - points[index - 1][0], point[1] - points[index - 1][1]) * M_PER_DEG
    return { latitude_deg: point[0], longitude_deg: point[1], distance_m: distance, elevation_m: 100,
      grade_pct: 0, break_before: false }
  })
  return { distance_m: distance, ascent_m: 0, ascent_complete: true, smoothing_window_m: 50, preview_limited: false,
    segments: offsets.map(offset => ({ track_index: 0, segment_index: 0, offset_m: offset, distance_m: distance,
      points: withDistance })) }
}

describe('direction of travel for the heading-up map (#167)', () => {
  it('computes compass bearings', () => {
    expect(bearingDeg({ latitude_deg: 0, longitude_deg: 0 }, { latitude_deg: 1, longitude_deg: 0 })).toBeCloseTo(0, 6)
    expect(bearingDeg({ latitude_deg: 0, longitude_deg: 0 }, { latitude_deg: 0, longitude_deg: 1 })).toBeCloseTo(90, 6)
    expect(bearingDeg({ latitude_deg: 0, longitude_deg: 0 }, { latitude_deg: -1, longitude_deg: 0 })).toBeCloseTo(180, 6)
    expect(bearingDeg({ latitude_deg: 0, longitude_deg: 0 }, { latitude_deg: 0, longitude_deg: -1 })).toBeCloseTo(270, 6)
    expect(bearingDeg({ latitude_deg: 0, longitude_deg: 179.999 }, { latitude_deg: 0, longitude_deg: -179.999 })).toBeCloseTo(90, 3)
  })
  it('looks 40 m ahead on the route, so a bend turns the map before the rider reaches it', () => {
    const corner = 100 / M_PER_DEG
    // 100 m east, then north.
    const data = route([[0, 0], [0, corner], [corner, corner]])
    expect(HEADING_AHEAD_M).toBe(40)
    expect(routeBearing(data, 0)).toBeCloseTo(90, 1)
    expect(routeBearing(data, 50)).toBeCloseTo(90, 1)
    // 20 m before the corner the chord already points half way round.
    expect(routeBearing(data, 80)).toBeCloseTo(45, 0)
    expect(routeBearing(data, 120)).toBeCloseTo(0, 1)
  })
  it('uses the last 40 m at the finish and has no direction on a degenerate route', () => {
    const east = route([[0, 0], [0, 100 / M_PER_DEG]])
    expect(routeBearing(east, 100)).toBeCloseTo(90, 1)
    expect(routeBearing(east, 1_000)).toBeCloseTo(90, 1)
    expect(routeBearing(route([[0, 0], [0, 0]]), 0)).toBeNull()
    expect(routeBearing(route([[0, 0]]), 0)).toBeNull()
    expect(routeBearing(east, Number.NaN)).toBeNull()
  })
  it('turns along the shorter way, at most 9 degrees per second, without wrapping', () => {
    expect(MAX_TURN_DEG_PER_S).toBe(9)
    expect(turnToward(350, 10, 10)).toBe(370)
    expect(turnToward(10, 350, 10)).toBe(-10)
    expect(turnToward(0, 90, 1)).toBe(9)
    expect(turnToward(0, -90, 0.5)).toBe(-4.5)
    expect(turnToward(0, 90, 10)).toBe(90) // a right-angle bend takes 10 s
    expect(turnToward(720, 5, 1)).toBe(725)
    expect(turnToward(0, 180, Number.POSITIVE_INFINITY)).toBe(-180)
    expect(turnToward(40, 90, -1)).toBe(40)
  })
})
