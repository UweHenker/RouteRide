import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { RouteProfileData } from '../src/api/routes'
import { loadSignposts, reportPlaceSignEvent } from '../src/api/places'
import { trainingProfile } from '../src/api/sessions'
import TrainingProfile from '../src/components/TrainingProfile'
import { SIGN_VISIBLE_MS } from '../src/features/placeSigns'
import { parseSignposts, REPEAT_GAP_M, SIGNPOST_LEAD_M, signpostEntries, signpostStyle,
  type Signpost } from '../src/features/signposts'
import { runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({ trainingProfile: vi.fn() }))

// Metres per degree of latitude on the mean sphere; longitude degrees at 50° N.
const M_PER_DEG = 111_195
const M_PER_DEG_LON = M_PER_DEG * Math.cos(50 * Math.PI / 180)
type Point = [number, number]
/** Position `north_m` / `east_m` from 50° N, 8° E as [lat, lon]. */
const at = (north_m: number, east_m = 0): Point => [50 + north_m / M_PER_DEG, 8 + east_m / M_PER_DEG_LON]

/** A route through the given corner points (metres north/east), points every 10 m. */
function route(...corners: [number, number][]): RouteProfileData {
  const points: RouteProfileData['segments'][number]['points'] = []
  let distance_m = 0
  for (let c = 1; c < corners.length; c++) {
    const [n0, e0] = corners[c - 1]
    const [n1, e1] = corners[c]
    const length = Math.hypot(n1 - n0, e1 - e0)
    const steps = Math.round(length / 10)
    for (let k = c === 1 ? 0 : 1; k <= steps; k++) {
      const t = k / steps
      const [latitude_deg, longitude_deg] = at(n0 + t * (n1 - n0), e0 + t * (e1 - e0))
      points.push({ distance_m: distance_m + t * length, latitude_deg, longitude_deg, elevation_m: 100,
        grade_pct: 0, break_before: points.length === 0 })
    }
    distance_m += length
  }
  return { distance_m, ascent_m: 0, ascent_complete: true, smoothing_window_m: 50, preview_limited: false,
    segments: [{ track_index: 0, segment_index: 0, offset_m: 0, distance_m, points }] }
}
/** A signposted way from the junction along the given points (metres north/east). */
function way(destinations: string[], ...path: [number, number][]): Signpost {
  return { destinations, refs: [], motorway: false, path: path.map(([n, e]) => at(n, e)) }
}
const element = (tags: Record<string, string>, ...path: [number, number][]) =>
  ({ type: 'way', tags: { highway: 'secondary', ...tags }, geometry: path.map(p => ({ lat: at(...p)[0], lon: at(...p)[1] })) })

describe('road signposts along the route (ADR 0055)', () => {
  // North 500 m, then right (east) 500 m.
  const turnRight = route([0, 0], [500, 0], [500, 500])

  it('shows the destination of the road the route turns onto, 100 m before the junction, with its arrow', () => {
    const entries = signpostEntries(turnRight, [way(['Ostdorf'], [500, 0], [500, 200])])
    expect(entries).toHaveLength(1)
    expect(entries[0].destinations).toEqual(['Ostdorf'])
    expect(entries[0].arrow).toBe('right')
    expect(entries[0].junction_m).toBeCloseTo(500, -1)
    expect(entries[0].distance_m).toBeCloseTo(500 - SIGNPOST_LEAD_M, -1)
  })
  it('ignores signposts of roads the route does not take', () => {
    const entries = signpostEntries(turnRight, [
      way(['Westdorf'], [500, 0], [500, -200]),
      way(['Nordstadt'], [500, 0], [700, 0]),
      // Leads to the junction instead of away from it (wrong direction of the same road).
      way(['Falschrichtung'], [500, 200], [500, 0]),
    ])
    expect(entries).toEqual([])
  })
  it('shows a straight-ahead destination and a left turn', () => {
    const left = route([0, 0], [300, 0], [300, -400])
    const entries = signpostEntries(left, [way(['Mitte'], [100, 0], [250, 0]), way(['Westdorf'], [300, 0], [300, -150])])
    expect(entries.map(e => [e.destinations[0], e.arrow])).toEqual([['Mitte', 'straight'], ['Westdorf', 'left']])
    // A junction closer to the start than the lead distance shows its sign from the start.
    expect(entries[0].distance_m).toBe(0)
  })
  it('reads destination:backward against the way direction', () => {
    const [signpost] = parseSignposts({ elements: [element({ 'destination:backward': 'Ostdorf', 'destination:forward': 'Weg' },
      [500, 200], [500, 0])] }).filter(s => s.destinations[0] === 'Ostdorf')
    const entries = signpostEntries(turnRight, [signpost])
    expect(entries.map(e => e.destinations)).toEqual([['Ostdorf']])
  })
  it('does not repeat the same destinations along a road mapped in several parts', () => {
    const straight = route([0, 0], [REPEAT_GAP_M + 1_500, 0])
    const parts = [200, 400, REPEAT_GAP_M + 600].map(start => way(['Nordstadt'], [start, 0], [start + 150, 0]))
    expect(signpostEntries(straight, parts).map(e => Math.round(e.junction_m / 100) * 100))
      .toEqual([200, REPEAT_GAP_M + 600])
  })
  it('keeps only valid roads, up to three destinations and the road number from the untrusted answer', () => {
    const parsed = parseSignposts({ elements: [
      element({ 'destination:forward': 'Mainz; Wiesbaden;Bingen;Worms', 'destination:ref:forward': 'B 9' }, [0, 0], [100, 0]),
      element({ destination: 'Autobahn', highway: 'motorway_link' }, [0, 0], [100, 0]),
      element({ 'destination:forward': 'x'.repeat(41) }, [0, 0], [100, 0]),
      element({ 'destination:ref': 'A 60' }, [0, 0], [100, 0]),
      { type: 'way', tags: { highway: 'primary', destination: 'Ohne Geometrie' } },
      { type: 'way', tags: { highway: 'primary', destination: 'Kaputt' }, geometry: [{ lat: 95, lon: 8 }, { lat: 50, lon: 8 }] },
      { type: 'node', tags: { destination: 'Kein Weg' }, lat: 50, lon: 8 },
      'unsinn',
    ] })
    expect(parsed.map(s => [s.destinations, s.refs, s.motorway])).toEqual([
      [['Mainz', 'Wiesbaden', 'Bingen'], ['B 9'], false],
      [['Autobahn'], [], true],
    ])
    expect(() => parseSignposts({ nope: true })).toThrow('Ungültige Antwort')
  })
  it('uses German signpost colours: yellow for roads, blue for motorways, neutral elsewhere', () => {
    expect(signpostStyle('DE', false).background).toBe('#f9d100')
    expect(signpostStyle('DE', true).background).toBe('#1f5aa6')
    expect(signpostStyle('FR', false).background).toBe('#fff')
  })
})

describe('road signpost on the live map (ADR 0055)', () => {
  // North 500 m, then right: the sign appears from 400 m on.
  const ride = route([0, 0], [500, 0], [500, 500])
  const live = (distance_m: number) => ({ ...runningSession, length_m: ride.distance_m, distance_m,
    remaining_m: ride.distance_m - distance_m })
  beforeEach(() => {
    vi.mocked(trainingProfile).mockReset().mockResolvedValue(ride)
    vi.mocked(loadSignposts).mockReset().mockResolvedValue(
      parseSignposts({ elements: [element({ 'destination:forward': 'Ostdorf', 'destination:ref:forward': 'L 3' }, [500, 0], [500, 200])] }))
    vi.mocked(reportPlaceSignEvent).mockReset()
  })
  afterEach(() => { vi.useRealTimers() })
  const signpostReports = () => vi.mocked(reportPlaceSignEvent).mock.calls.map(([report]) => report)
    .filter(report => report.kind === 'signpost')

  it('appears before the junction with arrow and road number, logs it without the destination and disappears after 10 s', async () => {
    const { rerender } = render(<TrainingProfile session={live(360)} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    await act(async () => { await Promise.resolve() })
    rerender(<TrainingProfile session={live(390)} stale={false} />)
    expect(screen.queryByRole('status', { name: /Wegweiser/ })).toBeNull()
    vi.useFakeTimers()
    rerender(<TrainingProfile session={live(420)} stale={false} />)
    const sign = screen.getByRole('status', { name: 'Wegweiser rechts: Ostdorf (L 3)' })
    expect(sign).toHaveTextContent('→')
    expect(sign).toHaveTextContent('L 3')
    expect(sign.closest('.route-signs')).not.toBeNull()
    const reports = signpostReports()
    expect(reports[0]).toMatchObject({ event: 'data', kind: 'signpost', places: 1, entries: 1 })
    expect(reports[1]).toMatchObject({ event: 'shown', kind: 'signpost', position_m: 420 })
    expect(JSON.stringify(reports)).not.toContain('Ostdorf')
    act(() => { vi.advanceTimersByTime(SIGN_VISIBLE_MS + 100) })
    expect(screen.queryByRole('status', { name: /Wegweiser/ })).toBeNull()
  })
  it('names missing signpost data without touching the ride and loads them again on request', async () => {
    vi.mocked(loadSignposts).mockRejectedValueOnce(new Error('Kartendienst nicht erreichbar (overpass-api.de: HTTP 504)'))
    render(<TrainingProfile session={live(380)} stale={false} />)
    const retry = await screen.findByRole('button', { name: 'Wegweiser erneut laden' })
    expect(screen.getByText(/Wegweiser nicht verfügbar/)).toHaveTextContent('HTTP 504')
    expect(signpostReports()).toEqual([{ event: 'data_failed', kind: 'signpost',
      message: 'Kartendienst nicht erreichbar (overpass-api.de: HTTP 504)' }])
    act(() => { retry.click() })
    await act(async () => { await Promise.resolve() })
    expect(loadSignposts).toHaveBeenCalledTimes(2)
    expect(screen.queryByText(/Wegweiser nicht verfügbar/)).toBeNull()
  })
})
