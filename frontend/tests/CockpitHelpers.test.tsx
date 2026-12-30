import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { RouteProfileData } from '../src/api/routes'
import { aheadSummary, elevationAt, gradeClass, previewRange, riddenCoordinates } from '../src/features/profileWindow'
import { gapPositions, originalPaceKmh, preparationHint, progressPct, recordingChip, trainerChip } from '../src/features/cockpit'
import useTheme, { applyTheme, initialTheme, THEME_KEY } from '../src/features/theme'
import { mapGeometry } from '../src/features/mapGeometry'
import { readySession, recordedSession, runningSession } from './trainingFixture'

// 2 km: flat to 1 km at 100 m, then +5 % to 1.5 km, then a gap without heights, then 2 km.
const route: RouteProfileData = {
  distance_m: 2000, ascent_m: null, ascent_complete: false, smoothing_window_m: 50, preview_limited: false,
  segments: [{ track_index: 0, segment_index: 0, offset_m: 0, distance_m: 1500, points: [
    { distance_m: 0, elevation_m: 100, grade_pct: 0, break_before: true, latitude_deg: 50, longitude_deg: 8 },
    { distance_m: 1000, elevation_m: 100, grade_pct: 5, break_before: false, latitude_deg: 50.01, longitude_deg: 8 },
    { distance_m: 1500, elevation_m: 125, grade_pct: 5, break_before: false, latitude_deg: 50.015, longitude_deg: 8 },
  ] }, { track_index: 0, segment_index: 1, offset_m: 1500, distance_m: 500, points: [
    { distance_m: 0, elevation_m: null, grade_pct: null, break_before: true, latitude_deg: 50.016, longitude_deg: 8 },
    { distance_m: 500, elevation_m: 130, grade_pct: null, break_before: false, latitude_deg: 50.02, longitude_deg: 8 },
  ] }],
}

describe('profile window of the cockpit (#205)', () => {
  it('shows the next kilometre, the last one near the finish and the whole of a short route', () => {
    expect(previewRange(2000, 300)).toEqual({ from_m: 300, to_m: 1300 })
    expect(previewRange(2000, 1800)).toEqual({ from_m: 1000, to_m: 2000 })
    expect(previewRange(2000, 2500)).toEqual({ from_m: 1000, to_m: 2000 })
    expect(previewRange(2000, -5)).toEqual({ from_m: 0, to_m: 1000 })
    expect(previewRange(600, 400)).toEqual({ from_m: 0, to_m: 600 })
  })
  it('interpolates heights and keeps missing heights unknown', () => {
    expect(elevationAt(route, 1250)).toBeCloseTo(112.5)
    expect(elevationAt(route, 1700)).toBeNull()
  })
  it('summarises the grade and height metres ahead', () => {
    const climb = aheadSummary(route, 1000, 250)
    expect(climb.span_m).toBe(250)
    expect(climb.grade_pct).toBeCloseTo(5)
    expect(climb.ascent_m).toBeCloseTo(12.5)
    expect(climb.descent_m).toBe(0)
    expect(aheadSummary(route, 0, 1000)).toMatchObject({ grade_pct: 0, ascent_m: 0 })
    // Missing heights ahead: no invented grade.
    expect(aheadSummary(route, 1400, 250)).toMatchObject({ grade_pct: null, ascent_m: null })
    // At the finish nothing remains.
    expect(aheadSummary(route, 2000, 250)).toMatchObject({ span_m: 0, grade_pct: null })
  })
  it('classifies grades for the preview colouring', () => {
    expect([gradeClass(null), gradeClass(1), gradeClass(3), gradeClass(7.5), gradeClass(-4)])
      .toEqual([null, 'flat', 'climb', 'steep', 'descent'])
  })
  it('cuts the ridden part of the map line at the position', () => {
    const geometry = mapGeometry(route)
    expect(riddenCoordinates(route, geometry.segments, 0)).toEqual([])
    const half = riddenCoordinates(route, geometry.segments, 500)
    expect(half).toHaveLength(1)
    expect(half[0][half[0].length - 1][0]).toBeCloseTo(50.005)
    const all = riddenCoordinates(route, geometry.segments, 2000)
    expect(all).toHaveLength(2)
  })
})

describe('cockpit values (#204, #207)', () => {
  it('computes the pace of the original ride only with timestamps', () => {
    expect(originalPaceKmh(recordedSession, false)).toBeCloseTo(40 / 3 * 3.6)
    expect(originalPaceKmh(recordedSession, true)).toBeNull()
    expect(originalPaceKmh(runningSession, false)).toBeNull()
    expect(originalPaceKmh({ ...recordedSession, elapsed_s: 0 }, false)).toBeNull()
  })
  it('places both markers on the schematic gap line', () => {
    expect(gapPositions(0)).toEqual({ training_pct: 50, original_pct: 50 })
    const ahead = gapPositions(200)
    expect(ahead.training_pct).toBeGreaterThan(50)
    expect(ahead.original_pct).toBeLessThan(50)
    expect(ahead.training_pct).toBeLessThanOrEqual(100)
    const behind = gapPositions(-5)
    expect(behind.training_pct).toBeLessThan(50)
    expect(behind.training_pct).toBeGreaterThan(40)
  })
  it('reports progress only from current data', () => {
    expect(progressPct(runningSession, false)).toBe(10)
    expect(progressPct(runningSession, true)).toBeNull()
    expect(progressPct({ ...runningSession, distance_m: 150 }, false)).toBe(100)
    expect(progressPct(null, false)).toBeNull()
  })
  it('never calls a trainer connected without a holding session', () => {
    expect(trainerChip(null, false, null)).toMatchObject({ value: 'Nicht verbunden', tone: 'neutral' })
    expect(trainerChip(null, false, 'KICKR CORE wird gesucht …').value).toBe('KICKR CORE wird gesucht …')
    expect(trainerChip(readySession, false, null)).toMatchObject({ value: 'MockTrainer, keine Hardware · verbunden', tone: 'neutral' })
    expect(trainerChip({ ...readySession, trainer_type: 'ble_gear' }, false, null).tone).toBe('ok')
    expect(trainerChip({ ...readySession, trainer_type: 'ble_test' }, false, null).value).toMatch(/simuliert/)
    expect(trainerChip({ ...readySession, state: 'fault' }, false, null).tone).toBe('error')
    expect(trainerChip({ ...readySession, state: 'finished' }, false, null).value).toBe('Nicht verbunden')
    expect(trainerChip(readySession, true, null)).toMatchObject({ value: 'Zustand unbekannt', tone: 'warn' })
  })
  it('shows recording states as they are', () => {
    expect(recordingChip({ ...readySession, recording_status: 'error' }, false).tone).toBe('error')
    expect(recordingChip(null, false).value).toBe('—')
  })
})

describe('colour scheme (#203)', () => {
  afterEach(() => { window.localStorage.clear(); delete document.documentElement.dataset.theme; vi.unstubAllGlobals() })
  it('follows the system preference until a choice is stored', () => {
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query.includes('dark') }))
    expect(initialTheme()).toBe('dark')
    window.localStorage.setItem(THEME_KEY, 'light')
    expect(initialTheme()).toBe('light')
    window.localStorage.setItem(THEME_KEY, 'neon')
    expect(initialTheme()).toBe('dark')
  })
  it('switches without restart and keeps the choice', () => {
    applyTheme('light')
    const { result } = renderHook(() => useTheme())
    expect(result.current.theme).toBe('light')
    act(() => result.current.choose('dark'))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(THEME_KEY)).toBe('dark')
    expect(result.current.persisted).toBe(true)
  })
  it('says so when the choice cannot be stored', () => {
    applyTheme('light')
    const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('full') })
    const { result } = renderHook(() => useTheme())
    act(() => result.current.choose('dark'))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(result.current.persisted).toBe(false)
    setItem.mockRestore()
  })
})

describe('next step without a ride', () => {
  const base = { hasRoute: true, simulate: false, quickStart: true, automatic: false, trainerReady: true }
  it('asks for a route only while none is loaded', () => {
    expect(preparationHint({ ...base, hasRoute: false })).toBe('Streckendatei über das Menü auswählen.')
    expect(preparationHint({ ...base, hasRoute: false, quickStart: false })).toMatch(/^Strecke über das Menü/)
    expect(preparationHint({ ...base, hasRoute: false, simulate: true })).toMatch(/^Strecke laden/)
    for (const change of [{}, { trainerReady: false }, { automatic: true }, { quickStart: false }, { simulate: true }]) {
      expect(preparationHint({ ...base, ...change })).toMatch(/^Strecke geladen\./)
    }
  })
  it('names what is still missing', () => {
    expect(preparationHint(base)).toContain('Training vorbereiten')
    expect(preparationHint({ ...base, trainerReady: false })).toContain('fehlt noch der Trainer')
    expect(preparationHint({ ...base, automatic: true, trainerReady: false })).toContain('sobald der Trainer gefunden ist')
  })
})
