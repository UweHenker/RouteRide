import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { crossedEntry, MAX_FRAME_STEP_M, parsePlaces, placeArea, placeEntries, PLACE_RADIUS_M, REENTRY_GAP_M,
  SIGN_VISIBLE_MS, signStyle, type Place } from '../src/features/placeSigns'
import type { RouteProfileData } from '../src/api/routes'
import TrainingProfile from '../src/components/TrainingProfile'
import { trainingProfile } from '../src/api/sessions'
import { loadPlaces, reportPlaceSignEvent } from '../src/api/places'
import { runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({ trainingProfile: vi.fn() }))

// Metres per degree of latitude on the mean sphere.
const M_PER_DEG = 111_195
/** A straight route due north from 50° N, 8° E, `length_m` long, points every 100 m. */
function northRoute(length_m: number): RouteProfileData {
  const points = Array.from({ length: Math.round(length_m / 100) + 1 }, (_, i) => ({
    distance_m: i * 100, latitude_deg: 50 + i * 100 / M_PER_DEG, longitude_deg: 8, elevation_m: 100,
    grade_pct: 0, break_before: i === 0 }))
  return { distance_m: length_m, ascent_m: 0, ascent_complete: true, smoothing_window_m: 50, preview_limited: false,
    segments: [{ track_index: 0, segment_index: 0, offset_m: 0, distance_m: length_m, points }] }
}
/** A place centre `along_m` north of the route start and `aside_m` east of the route. */
function placeAt(name: string, kind: Place['kind'], along_m: number, aside_m = 0): Place {
  return { name, kind, latitude_deg: 50 + along_m / M_PER_DEG,
    longitude_deg: 8 + aside_m / (M_PER_DEG * Math.cos(50 * Math.PI / 180)) }
}

describe('places along the route (#194)', () => {
  it('finds every place the route passes through, however small, at its edge', () => {
    const entries = placeEntries(northRoute(10_000), [placeAt('Kleinweiler', 'hamlet', 2_000),
      placeAt('Mitteldorf', 'village', 5_000), placeAt('Großstadt', 'town', 9_000, 200)])
    expect(entries.map(e => e.name)).toEqual(['Kleinweiler', 'Mitteldorf', 'Großstadt'])
    expect(entries[0].distance_m).toBeCloseTo(2_000 - PLACE_RADIUS_M.hamlet, -2)
    expect(entries[1].distance_m).toBeCloseTo(5_000 - PLACE_RADIUS_M.village, -2)
    expect(entries[2].distance_m).toBeLessThan(9_000 - 1_000)
  })
  it('ignores places the route only passes at a distance', () => {
    expect(placeEntries(northRoute(5_000), [placeAt('Abseits', 'village', 2_000, 900)])).toEqual([])
  })
  it('uses the outline of a place mapped as an area', () => {
    const lon = (m: number) => 8 + m / (M_PER_DEG * Math.cos(50 * Math.PI / 180))
    const lat = (m: number) => 50 + m / M_PER_DEG
    const outline: [number, number][] = [[lat(3_000), lon(-300)], [lat(3_000), lon(300)], [lat(4_000), lon(300)],
      [lat(4_000), lon(-300)], [lat(3_000), lon(-300)]]
    const entries = placeEntries(northRoute(6_000), [{ name: 'Flächenort', kind: 'village', outline,
      latitude_deg: lat(3_500), longitude_deg: 8 }])
    expect(entries).toHaveLength(1)
    expect(entries[0].distance_m).toBeGreaterThanOrEqual(3_000)
    expect(entries[0].distance_m).toBeLessThan(3_030)
  })
  it('switches directly between neighbouring places and shows a place again after a loop, not at its edge', () => {
    const neighbours = placeEntries(northRoute(3_000), [placeAt('A-Dorf', 'village', 1_000),
      placeAt('B-Dorf', 'village', 1_900)])
    expect(neighbours.map(e => e.name)).toEqual(['A-Dorf', 'B-Dorf'])
    // Out and back through the same village: the second pass is a new entry.
    const route = northRoute(4_000)
    const back = route.segments[0].points.slice(0, -1).reverse().map((p, i) => ({ ...p, distance_m: 4_000 + (i + 1) * 100 }))
    route.segments[0].points.push(...back)
    route.distance_m = route.segments[0].distance_m = 8_000
    const loop = placeEntries(route, [placeAt('Rundort', 'village', 1_000)])
    expect(loop.map(e => e.name)).toEqual(['Rundort', 'Rundort'])
    // Briefly leaving at the edge (a short gap below REENTRY_GAP_M) is no new entry.
    const edge = placeEntries(northRoute(3_000), [placeAt('Rand', 'hamlet', 500, 240), placeAt('Rand', 'hamlet', 700, 240)])
    expect(edge).toHaveLength(1)
    expect(REENTRY_GAP_M).toBeGreaterThan(100)
  })
  it('reports only places crossed between two consecutive fresh positions', () => {
    const entries = [{ distance_m: 500, name: 'A' }, { distance_m: 900, name: 'B' }]
    expect(crossedEntry(entries, 480, 505)?.name).toBe('A')
    expect(crossedEntry(entries, 505, 530)).toBeNull()
    expect(crossedEntry(entries, 505, 505)).toBeNull()
    // Reload or resume far into the route: the places in between show no sign.
    expect(crossedEntry(entries, 0, MAX_FRAME_STEP_M + 600)).toBeNull()
    // Backwards (a new session) never shows a sign.
    expect(crossedEntry(entries, 950, 495)).toBeNull()
  })
})

describe('place query and answer (#194)', () => {
  it('asks only for coarse grid boxes along the route and the start cell, not for the track', () => {
    // One box of 0.1° cells: the route's cells and their neighbours, merged.
    expect(placeArea(northRoute(5_000))).toEqual({ boxes: '49.9,7.9,50.2,8.2', centre: '50.05,8.05' })
    // A long east-west route stays a thin corridor.
    const east = northRoute(200)
    east.segments[0].points = Array.from({ length: 301 }, (_, i) => ({ distance_m: i * 1_000, latitude_deg: 50.05,
      longitude_deg: 8 + i * 1_000 / (M_PER_DEG * Math.cos(50 * Math.PI / 180)), elevation_m: 0, grade_pct: 0,
      break_before: i === 0 }))
    const boxes = placeArea(east)!.boxes.split(';').map(box => box.split(',').map(Number))
    expect(boxes).toHaveLength(1)
    expect(boxes[0][2] - boxes[0][0]).toBeCloseTo(0.3, 6)
  })
  it('sends no query for routes without points or in polar regions', () => {
    const empty = northRoute(0)
    empty.segments[0].points = []
    expect(placeArea(empty)).toBeNull()
    const polar = northRoute(200)
    polar.segments[0].points.forEach(p => { p.latitude_deg = 86 })
    expect(placeArea(polar)).toBeNull()
  })
  it('keeps only valid named places and the country from the untrusted answer', () => {
    const data = parsePlaces({ elements: [
      { type: 'node', lat: 50.1, lon: 8.1, tags: { place: 'village', name: ' Musterdorf ' } },
      { type: 'node', lat: 50.1, lon: 8.1, tags: { place: 'suburb', name: 'Stadtteil' } },
      { type: 'node', lat: 95, lon: 8.1, tags: { place: 'hamlet', name: 'Kaputt' } },
      { type: 'node', lat: 50.1, lon: 8.1, tags: { place: 'hamlet' } },
      { type: 'node', lat: 50.1, lon: 8.1, tags: { place: 'hamlet', name: 'x'.repeat(200) } },
      { type: 'way', tags: { place: 'hamlet', name: 'Offen' }, geometry: [{ lat: 50, lon: 8 }, { lat: 50.1, lon: 8 }] },
      { type: 'way', tags: { place: 'town', name: 'Fläche' }, geometry: [{ lat: 50, lon: 8 }, { lat: 50, lon: 8.1 },
        { lat: 50.1, lon: 8.1 }, { lat: 50, lon: 8 }] },
      { type: 'area', tags: { 'ISO3166-1': 'DE', name: 'Deutschland' } }, 'Unsinn', null,
    ] })
    expect(data.country).toBe('DE')
    expect(data.places.map(p => p.name)).toEqual(['Musterdorf', 'Fläche'])
    expect(data.places[1].outline).toHaveLength(4)
    expect(() => parsePlaces({ error: 'x' })).toThrow()
    expect(parsePlaces({ elements: [] })).toEqual({ places: [], country: null })
  })
  it('shows the German sign in Germany and wherever no own style exists', () => {
    expect(signStyle('DE')).toMatchObject({ background: '#f9d100', frame: '#111', text: '#111' })
    expect(signStyle(null)).toBe(signStyle('DE'))
    expect(signStyle('XX')).toBe(signStyle('DE'))
    expect(signStyle('CH').background).not.toBe(signStyle('DE').background)
  })
})

describe('place-name sign on the live map (#194)', () => {
  const route = northRoute(2_000)
  beforeEach(() => {
    vi.mocked(trainingProfile).mockReset().mockResolvedValue(route)
    vi.mocked(loadPlaces).mockReset().mockResolvedValue({ places: [placeAt('Musterdorf', 'village', 1_000)], country: 'DE' })
  })
  afterEach(() => { vi.useRealTimers() })
  const at = (distance_m: number) => ({ ...runningSession, length_m: 2_000, distance_m, remaining_m: 2_000 - distance_m })

  it('appears when entering the place, left of the track, and disappears after 10 s', async () => {
    const { rerender } = render(<TrainingProfile session={at(350)} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    await act(async () => { await Promise.resolve() })
    expect(loadPlaces).toHaveBeenCalledTimes(1)
    rerender(<TrainingProfile session={at(380)} stale={false} />)
    expect(screen.queryByRole('status', { name: /Ortseinfahrt/ })).toBeNull()
    vi.useFakeTimers()
    rerender(<TrainingProfile session={at(440)} stale={false} />)
    const sign = screen.getByRole('status', { name: 'Ortseinfahrt: Musterdorf' })
    expect(sign).toHaveTextContent('Musterdorf')
    expect(sign).toHaveClass('place-sign')
    expect(sign.style.background).toContain('249, 209, 0')
    expect(sign.closest('.route-map-frame')).not.toBeNull()
    act(() => { vi.advanceTimersByTime(SIGN_VISIBLE_MS - 100) })
    rerender(<TrainingProfile session={at(600)} stale={false} />)
    expect(screen.getByRole('status', { name: 'Ortseinfahrt: Musterdorf' })).toBeInTheDocument()
    act(() => { vi.advanceTimersByTime(200) })
    expect(screen.queryByRole('status', { name: /Ortseinfahrt/ })).toBeNull()
  })
  it('shows no sign when the view opens or returns from stale data inside the place', async () => {
    const { rerender } = render(<TrainingProfile session={at(450)} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    await act(async () => { await Promise.resolve() })
    rerender(<TrainingProfile session={at(470)} stale={false} />)
    expect(screen.queryByRole('status', { name: /Ortseinfahrt/ })).toBeNull()
    rerender(<TrainingProfile session={at(490)} stale />)
    rerender(<TrainingProfile session={at(520)} stale={false} />)
    rerender(<TrainingProfile session={at(540)} stale={false} />)
    expect(screen.queryByRole('status', { name: /Ortseinfahrt/ })).toBeNull()
    expect(screen.getByText(/Ortsnamen kommen aus/)).toHaveTextContent('nicht die Streckendatei')
  })
  it('names missing place data without touching the ride and loads them again on request', async () => {
    vi.mocked(loadPlaces).mockRejectedValueOnce(new Error('Ortsdienst nicht erreichbar (overpass-api.de: HTTP 504)'))
    render(<TrainingProfile session={at(380)} stale={false} />)
    const retry = await screen.findByRole('button', { name: 'Ortsdaten erneut laden' })
    expect(screen.getByText(/Ortsschilder nicht verfügbar/)).toHaveTextContent('overpass-api.de: HTTP 504')
    expect(screen.getByRole('img', { name: /Live-Höhenprofil/ })).toBeInTheDocument()
    act(() => { retry.click() })
    await act(async () => { await Promise.resolve() })
    expect(loadPlaces).toHaveBeenCalledTimes(2)
    expect(screen.queryByText(/Ortsschilder nicht verfügbar/)).toBeNull()
  })
})

describe('place-name signs in the log file (#219)', () => {
  const route = northRoute(2_000)
  // Musterdorf: village centre 1,000 m along the route, radius 600 m. The edge lies at 400 m; the first
  // route sample inside it (every SAMPLE_STEP_M = 25 m) is at 425 m.
  const ENTRY_M = 425
  beforeEach(() => {
    vi.mocked(trainingProfile).mockReset().mockResolvedValue(route)
    vi.mocked(loadPlaces).mockReset().mockResolvedValue({ places: [placeAt('Musterdorf', 'village', 1_000)], country: 'DE' })
    vi.mocked(reportPlaceSignEvent).mockReset()
  })
  const at = (distance_m: number) => ({ ...runningSession, length_m: 2_000, distance_m, remaining_m: 2_000 - distance_m })
  // Place-name reports only; signpost reports carry kind 'signpost' (ADR 0055).
  const reports = () => vi.mocked(reportPlaceSignEvent).mock.calls.map(([report]) => report)
    .filter(report => report.kind === undefined)
  async function ready(distance_m: number) {
    const view = render(<TrainingProfile session={at(distance_m)} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    await act(async () => { await Promise.resolve() })
    return view
  }

  it('logs the loaded data with the expected entries and every sign shown, without the place name', async () => {
    const { rerender } = await ready(350)
    expect(reports()).toEqual([{ event: 'data', places: 1, entries: 1, entries_m: [ENTRY_M], country: 'DE' }])
    rerender(<TrainingProfile session={at(380)} stale={false} />)
    rerender(<TrainingProfile session={at(440)} stale={false} />)
    expect(screen.getByRole('status', { name: 'Ortseinfahrt: Musterdorf' })).toBeInTheDocument()
    expect(reports().slice(1)).toEqual([{ event: 'shown', entry_m: ENTRY_M, position_m: 440 }])
    expect(JSON.stringify(reports())).not.toContain('Musterdorf')
  })
  it('logs an entry skipped by a position jump', async () => {
    const { rerender } = await ready(350)
    rerender(<TrainingProfile session={at(350 + MAX_FRAME_STEP_M + 50)} stale={false} />)
    expect(screen.queryByRole('status', { name: /Ortseinfahrt/ })).toBeNull()
    expect(reports().slice(1)).toEqual([{ event: 'missed', reason: 'jump', entry_m: ENTRY_M,
      position_m: 350 + MAX_FRAME_STEP_M + 50, from_m: 350 }])
  })
  it('logs an entry passed while the live data were stale', async () => {
    const { rerender } = await ready(350)
    rerender(<TrainingProfile session={at(380)} stale />)
    rerender(<TrainingProfile session={at(450)} stale={false} />)
    expect(screen.queryByRole('status', { name: /Ortseinfahrt/ })).toBeNull()
    expect(reports().slice(1)).toEqual([{ event: 'missed', reason: 'stale', entry_m: ENTRY_M, position_m: 450, from_m: 350 }])
  })
  it('logs an entry passed before the place data arrived', async () => {
    let answer: (data: { places: Place[]; country: string | null }) => void = () => {}
    vi.mocked(loadPlaces).mockReturnValueOnce(new Promise(resolve => { answer = resolve }))
    const { rerender } = await ready(350)
    rerender(<TrainingProfile session={at(380)} stale={false} />)
    rerender(<TrainingProfile session={at(450)} stale={false} />)
    expect(reports()).toEqual([])
    await act(async () => { answer({ places: [placeAt('Musterdorf', 'village', 1_000)], country: 'DE' }) })
    expect(reports()).toEqual([
      { event: 'data', places: 1, entries: 1, entries_m: [ENTRY_M], country: 'DE' },
      { event: 'missed', reason: 'data_late', entry_m: ENTRY_M, position_m: 450, from_m: 350 }])
  })
  it('logs no missed sign when the view opens inside the place', async () => {
    const { rerender } = await ready(450)
    rerender(<TrainingProfile session={at(470)} stale={false} />)
    expect(reports().map(report => report.event)).toEqual(['data'])
  })
  it('logs a failed place lookup with its reason', async () => {
    vi.mocked(loadPlaces).mockRejectedValueOnce(new Error('Ortsdienst nicht erreichbar (overpass-api.de: HTTP 504)'))
    render(<TrainingProfile session={at(380)} stale={false} />)
    await screen.findByRole('button', { name: 'Ortsdaten erneut laden' })
    expect(reports()).toEqual([{ event: 'data_failed', message: 'Ortsdienst nicht erreichbar (overpass-api.de: HTTP 504)' }])
  })
})
