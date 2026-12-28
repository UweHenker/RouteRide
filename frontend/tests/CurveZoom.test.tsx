import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as L from 'leaflet'
import RouteMap, { LIVE_POINT_OFFSET, type RidePhase } from '../src/components/RouteMap'
import { validProfile, type RouteProfileData, type TightCurve } from '../src/api/routes'
import { APPROACH_M, CLOSE_M, CURVE_ZOOM_KEY, nextCurveZoom, storeCurveZoom, storedCurveZoom, targetZoom, type CurveZoomState } from '../src/features/curveZoom'

const curve = (start_m: number, length_m = 40): TightCurve => ({ start_m, apex_m: start_m + length_m / 2, end_m: start_m + length_m })
const BASE = 14

/** Zoom level at every metre of a ride. */
function ride(curves: TightCurve[], to_m: number, speed: (d: number) => number = () => 6, step_m = 1) {
  const zooms: number[] = []
  let state: CurveZoomState | null = null
  for (let d = 0; d <= to_m; d += step_m) {
    state = nextCurveZoom(state, curves, d, speed(d), BASE)
    zooms.push(state ? targetZoom(state, 19) : BASE)
  }
  return zooms
}
const steps = (zooms: number[]) => zooms.filter((zoom, i) => i === 0 || zoom !== zooms[i - 1])

describe('curve zoom stages (#259)', () => {
  it('goes Z, Z+1, Z+2 and back to Z for a hairpin', () => {
    const zooms = ride([curve(500)], 700)
    expect(steps(zooms)).toEqual([BASE, BASE + 1, BASE + 2, BASE])
    expect(zooms.indexOf(BASE + 1)).toBe(500 - APPROACH_M)
    expect(zooms.indexOf(BASE + 2)).toBe(500 - CLOSE_M)
    expect(zooms[540]).toBe(BASE + 2)
    expect(zooms[560]).toBe(BASE)
  })
  it('does nothing without tight curves', () => {
    expect(steps(ride([], 2000))).toEqual([BASE])
  })
  it.each([[60], [130]])('keeps one zoom without flicker for curves %s m apart', gap => {
    const curves = [curve(500), curve(540 + gap), curve(580 + 2 * gap)]
    expect(steps(ride(curves, 1200))).toEqual([BASE, BASE + 1, BASE + 2, BASE])
  })
  it('returns to Z between curves far apart and never adds up', () => {
    expect(steps(ride([curve(500), curve(1500)], 2000))).toEqual([BASE, BASE + 1, BASE + 2, BASE, BASE + 1, BASE + 2, BASE])
  })
  it('zooms earlier at higher speed and never flickers when the speed changes', () => {
    expect(ride([curve(500)], 700, () => 20).indexOf(BASE + 1)).toBe(340)
    // Fast approach, then braking: the approach distance shrinks again.
    expect(steps(ride([curve(500)], 700, d => d < 380 ? 20 : 3))).toEqual([BASE, BASE + 1, BASE + 2, BASE])
  })
  it('skips the first stage when a position jumps right before the curve', () => {
    expect(steps(ride([curve(500)], 700, () => 6, 95))).toEqual([BASE, BASE + 2, BASE])
  })
  it('respects the highest zoom level', () => {
    const state = nextCurveZoom(null, [curve(10)], 0, 5, 18)!
    expect([targetZoom(state, 19), targetZoom({ ...state, base: 19 }, 19)]).toEqual([19, 19])
  })
  it('starts anew after a jump backwards', () => {
    const state = nextCurveZoom(null, [curve(500)], 480, 5, BASE)
    expect(nextCurveZoom(state, [curve(500)], 100, 5, BASE)).toBeNull()
  })
  it('is on until it is switched off, also with unreadable storage', () => {
    window.localStorage.clear()
    expect(storedCurveZoom()).toBe(true)
    expect(storeCurveZoom(false)).toBe(true)
    expect([storedCurveZoom(), window.localStorage.getItem(CURVE_ZOOM_KEY)]).toEqual([false, 'off'])
    window.localStorage.clear()
    const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
    expect(storedCurveZoom()).toBe(true)
    get.mockRestore()
  })
})

const route: RouteProfileData = { distance_m: 2000, ascent_m: 0, ascent_complete: true, smoothing_window_m: 50, preview_limited: false,
  tight_curves: [curve(500)],
  segments: [{ track_index: 0, segment_index: 0, offset_m: 0, distance_m: 2000, points: [0, 500, 1000, 1500, 2000].map((d, i) => ({
    distance_m: d, elevation_m: 100, grade_pct: 0, break_before: i === 0, latitude_deg: 50 + d / 111195, longitude_deg: 8 })) }] }

describe('curve zoom on the live map (#259)', () => {
  let reduced = true
  beforeEach(() => {
    reduced = true
    vi.stubGlobal('matchMedia', () => ({ matches: reduced }))
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
  })
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers() })
  function live(profile = route) {
    const view = vi.spyOn(L.Map.prototype, 'setView')
    const props = { curveZoom: true, phase: 'riding' as RidePhase, profile }
    const element = (d: number) => <RouteMap live {...props} speed_mps={6} distance_m={d}
      position={{ latitude_deg: 50 + d / 111195, longitude_deg: 8 }} />
    const { rerender } = render(element(0))
    const map = view.mock.contexts.at(-1)! as L.Map
    return { map, at: (d: number, change: Partial<typeof props> = {}) => { Object.assign(props, change); rerender(element(d)); return map.getZoom() } }
  }
  it('zooms in two stages, follows the ride and restores the chosen zoom', () => {
    const { map, at } = live()
    map.setZoom(15)
    expect([at(390), at(405), at(480), at(520), at(560)]).toEqual([15, 16, 17, 17, 15])
    at(480)
    const point = map.latLngToContainerPoint([50 + 480 / 111195, 8])
    expect(point.y).toBeCloseTo(map.getSize().y * (0.5 + LIVE_POINT_OFFSET), 0)
  })
  it('leaves the map alone after a manual zoom in this curve only', () => {
    const { map, at } = live({ ...route, tight_curves: [curve(500), curve(1500)] })
    map.setZoom(14)
    expect(at(405)).toBe(15)
    map.setZoom(13)
    expect([at(480), at(560), at(900)]).toEqual([13, 13, 13])
    expect([at(1405), at(1560)]).toEqual([14, 13])
  })
  it('does not zoom during a pause and restores the zoom at the end of the ride', () => {
    const { map, at } = live()
    map.setZoom(14)
    expect(at(405)).toBe(15)
    expect(at(480, { phase: 'paused' })).toBe(15)
    expect(at(480, { phase: 'riding' })).toBe(16)
    expect(at(480, { phase: 'over' })).toBe(14)
  })
  it('restores the zoom when it is switched off and stays off', () => {
    const { map, at } = live()
    map.setZoom(14)
    expect(at(480)).toBe(16)
    expect([at(481, { curveZoom: false }), at(490)]).toEqual([14, 14])
  })
  it('moves smoothly, keeps the live point in place meanwhile and lets the rider interrupt', () => {
    reduced = false
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] })
    const { map, at } = live()
    map.setZoom(14)
    at(405)
    act(() => { vi.advanceTimersByTime(450) })
    expect(map.getZoom()).toBeGreaterThan(14.2)
    expect(map.getZoom()).toBeLessThan(14.8)
    at(412)
    act(() => { vi.advanceTimersByTime(50) })
    expect(map.latLngToContainerPoint([50 + 412 / 111195, 8]).y).toBeCloseTo(map.getSize().y * (0.5 + LIVE_POINT_OFFSET), -1)
    act(() => { vi.advanceTimersByTime(1000) })
    expect(map.getZoom()).toBe(15)
    at(480)
    act(() => { vi.advanceTimersByTime(300) })
    map.setZoom(12)
    act(() => { vi.advanceTimersByTime(2000) })
    expect(map.getZoom()).toBe(12)
    expect(at(560)).toBe(12)
  })
})

describe('tight curves in the profile contract', () => {
  it('accepts ordered curves on the route and rejects anything else', () => {
    expect(validProfile(route)).toBe(true)
    for (const bad of [[{ start_m: 5 }], [curve(500), curve(100)], [curve(1990)], 'x', [{ start_m: 5, apex_m: 1, end_m: 9 }]]) {
      expect(validProfile({ ...route, tight_curves: bad })).toBe(false)
    }
  })
})
