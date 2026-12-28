import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel from '../src/components/TrainingPanel'
import TrainingProfile from '../src/components/TrainingProfile'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, trainingAction, trainingProfile } from '../src/api/sessions'
import { subscribeLive } from '../src/api/live'
import { THEME_KEY } from '../src/features/theme'
import type { RouteProfileData } from '../src/api/routes'
import { pausedSession, readySession, recordedSession, runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(),
}))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))

// 3 km route: flat 1 km, 6 % climb over 1 km, flat 1 km.
const route: RouteProfileData = {
  distance_m: 3000, ascent_m: 60, ascent_complete: true, smoothing_window_m: 50, preview_limited: false,
  segments: [{ track_index: 0, segment_index: 0, offset_m: 0, distance_m: 3000, points: [0, 500, 1000, 1500, 2000, 2500, 3000].map((d, i) => ({
    distance_m: d, elevation_m: d <= 1000 ? 100 : d >= 2000 ? 160 : 100 + (d - 1000) * 0.06,
    grade_pct: d > 1000 && d <= 2000 ? 6 : 0, break_before: i === 0, latitude_deg: 50 + d / 100000, longitude_deg: 8 })) }],
}
const riding = { ...recordedSession, length_m: 3000, distance_m: 900, remaining_m: 2100, elapsed_s: 120, elevation_m: 100,
  original: { ...recordedSession.original, distance_m: 600 } }

function Panel() {
  const feed = useLiveSession()
  return <TrainingPanel candidate={null} feed={feed} />
}
const emit = (session: typeof riding) => act(async () => { vi.mocked(subscribeLive).mock.calls[0][0](session) })

beforeEach(() => {
  vi.mocked(subscribeLive).mockClear()
  vi.mocked(trainingProfile).mockReset().mockResolvedValue(route)
  vi.mocked(currentSession).mockReset().mockResolvedValue(riding)
  vi.mocked(trainingAction).mockReset()
  document.documentElement.dataset.theme = 'light'
})
afterEach(() => { window.localStorage.clear() })

describe('performance cockpit (#203–#207)', () => {
  it('switches the colour scheme without restart and stores it', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    const toggle = screen.getByRole('button', { name: 'Dunkles Design' })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(toggle)
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(THEME_KEY)).toBe('dark')
    expect(toggle).toHaveAttribute('aria-pressed', 'true')
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('enters and leaves the map focus with the controls still reachable', async () => {
    const { container } = render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    const panel = container.querySelector('.training-panel')!
    const focus = screen.getByRole('button', { name: 'Kartenfokus' })
    fireEvent.click(focus)
    expect(panel).toHaveAttribute('data-view', 'map')
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Training beenden' })).toBeEnabled()
    fireEvent.click(focus)
    expect(panel).toHaveAttribute('data-view', 'cockpit')
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('shows route progress, the gap in metres and both markers on the schematic line', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    expect(screen.getByRole('progressbar', { name: 'Streckenfortschritt' })).toHaveAttribute('aria-valuenow', '30')
    expect(screen.getByText('Gesamt 3,0 km')).toBeInTheDocument()
    const comparison = screen.getByRole('region', { name: '◆ Vergleich mit Originalfahrt' })
    expect(comparison).toHaveClass('comparison-ahead')
    expect(within(comparison).getByText('+300 m')).toBeInTheDocument()
    expect(within(comparison).getByText('Vorsprung')).toBeInTheDocument()
    expect(within(comparison).getByRole('img', { name: /du liegst vor der Originalfahrt/ })).toBeInTheDocument()
    // Pace of the original: 600 m in 120 s.
    expect(comparison).toHaveTextContent('18,0 km/h')
    // Overtaken: sign, colour class and text change together.
    await emit({ ...riding, distance_m: 500, elapsed_s: 121 })
    expect(within(comparison).getByText('−100 m')).toBeInTheDocument()
    expect(within(comparison).getByText('Rückstand')).toBeInTheDocument()
    expect(comparison).toHaveClass('comparison-behind')
    await emit({ ...riding, distance_m: 600, elapsed_s: 122 })
    expect(within(comparison).getByText('Gleichauf')).toBeInTheDocument()
    expect(comparison).toHaveClass('comparison-level')
  })
  it('does not offer an opponent without usable timestamps', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...runningSession, length_m: 3000 })
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    const comparison = screen.getByRole('region', { name: '◆ Vergleich mit Originalfahrt' })
    expect(comparison).toHaveTextContent('Kein Gegner')
    expect(within(comparison).queryByRole('img')).toBeNull()
    expect(comparison).toHaveClass('comparison-none')
  })
  it('marks where each value comes from without changing its text', async () => {
    const { container } = render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    const source = (label: string) => [...container.querySelectorAll('.main-metrics dt')]
      .find(dt => dt.textContent === label)!.getAttribute('data-source')
    expect([source('Leistung'), source('Geschwindigkeit'), source('Steigung'), source('Originalleistung (geschätzt)')])
      .toEqual(['gemessen', 'berechnet', 'Strecke', 'geschätzt'])
    // The first row shows plain values without their source, as the rider asked.
    expect([source('Gefahrene Distanz'), source('Restdistanz'), source('Erwartete Ankunft')]).toEqual([null, null, null])
  })
  it('shows trainer and recording state as they are, also when the stream is stale', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    expect(screen.getByRole('list', { name: 'Trainerverbindung' })).toHaveTextContent('MockTrainer, keine Hardware · verbunden')
    const chips = screen.getByRole('list', { name: 'Sitzungsstatus' })
    expect(chips).not.toHaveTextContent('Zwift Click')
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(screen.getByRole('list', { name: 'Trainerverbindung' })).toHaveTextContent('Zustand unbekannt')
    expect(chips).toHaveTextContent('Daten nicht aktuell')
    expect(screen.getByRole('button', { name: 'Training beenden' })).toBeEnabled()
  })
  it('keeps start, pause and stop rules of the state machine', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...pausedSession, length_m: 3000 })
    render(<Panel />)
    await screen.findByText('Pausiert', { exact: true })
    expect(screen.getByRole('button', { name: 'Fortsetzen' })).toHaveTextContent('Fortsetzen')
    expect(screen.queryByRole('button', { name: 'Pause' })).not.toBeInTheDocument()
    await emit({ ...riding, state: 'finished', reason: 'completed' })
    expect(screen.getByRole('button', { name: 'Training beenden' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
  })
})

describe('elevation profile with 1-km preview (#205)', () => {
  it('switches between the whole route and the next kilometre without touching the session', async () => {
    const { container } = render(<TrainingProfile session={riding} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    expect(screen.getByRole('button', { name: 'Gesamt' })).toHaveAttribute('aria-pressed', 'true')
    expect(container.querySelector('.profile-facts')).toHaveTextContent('Anstieg gesamt60 m')
    expect(container.querySelector('.profile-facts')).toHaveTextContent('Steigung in 250 m+3,6 %')
    expect(container.querySelectorAll('.profile-grade')).toHaveLength(0)
    fireEvent.click(screen.getByRole('button', { name: 'Nächste 1 km' }))
    expect(screen.getByRole('img', { name: /Vorschau/ })).toBeInTheDocument()
    expect(container.querySelector('.profile-facts')).toHaveTextContent('Nächster km+54 / −0 Hm')
    expect(container.querySelectorAll('.profile-grade-steep').length).toBeGreaterThan(0)
    expect(screen.getByText('0,90 km')).toBeInTheDocument()
    expect(screen.getByText('1,90 km')).toBeInTheDocument()
    expect(trainingProfile).toHaveBeenCalledTimes(1)
  })
  it('keeps the preview inside the route at the finish and hides the marker while stale', async () => {
    const { container, rerender } = render(<TrainingProfile session={{ ...riding, distance_m: 3000, remaining_m: 0 }} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    fireEvent.click(screen.getByRole('button', { name: 'Nächste 1 km' }))
    expect(screen.getByText('2,00 km')).toBeInTheDocument()
    expect(screen.getByText('3,00 km')).toBeInTheDocument()
    expect(container.querySelector('.live-profile-marker')).not.toBeNull()
    rerender(<TrainingProfile session={riding} stale />)
    expect(container.querySelector('.live-profile-marker')).toBeNull()
    expect(container.querySelector('.profile-facts')).toHaveTextContent('Höhe—')
  })
  it('says so when the route has no heights', async () => {
    const flat = { ...route, ascent_m: null, segments: route.segments.map(s => ({ ...s, points: s.points.map(p => ({ ...p, elevation_m: null, grade_pct: null })) })) }
    vi.mocked(trainingProfile).mockResolvedValue(flat)
    const { container } = render(<TrainingProfile session={{ ...riding, elevation_m: null, original: { ...riding.original, elevation_m: null } }} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    expect(screen.getByText('Keine Höhenangaben')).toBeInTheDocument()
    expect(container.querySelector('.profile-facts')).toHaveTextContent('Anstieg gesamt—')
    expect(container.querySelector('.profile-facts')).toHaveTextContent('Steigung in 250 m—')
  })
  it('draws the ridden part of the live map up to the position', async () => {
    const { container, rerender } = render(<TrainingProfile session={riding} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    const ridden = () => container.querySelector('.route-map-ridden')?.getAttribute('d') ?? ''
    expect(ridden()).not.toBe('')
    rerender(<TrainingProfile session={{ ...riding, distance_m: 0 }} stale={false} />)
    expect(ridden()).toMatch(/^$|M0 0/)
    expect(readySession.state).toBe('ready')
  })
})
