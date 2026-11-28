import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import TrainingHistory, { HistoryChart } from '../src/components/TrainingHistory'
import { listHistory, loadHistory, type HistorySession, type HistorySample } from '../src/api/history'
import { analysisFor } from './analysisFixture'
import { readySession } from './trainingFixture'

const id = '11111111-1111-4111-8111-111111111111'
const time = '2026-11-27T12:00:00+00:00'
const session: HistorySession = { id, route_name: 'Testfahrt', route_id: null, track_index: 0, segment_index: 0,
  length_m: 12000, trainer_type: 'mock', settings: readySession.settings,
  gearbox: { ratios: readySession.gear.ratios, start_gear: 12 }, load_mode: 'simulation', started_at: time,
  updated_at: time, ended_at: time, status: 'stopped', reason: 'stopped', elapsed_s: 3661,
  distance_m: 1234, last_sequence: 3 }
const sample: HistorySample = { sequence: 1, recorded_at: time, kind: 'telemetry', state: 'running', reason: 'running',
  elapsed_s: 1, distance_m: 1, power_w: 150, cadence_rpm: 80, virtual_speed_mps: 5,
  trainer_speed_mps: 5, grade_pct: 0, elevation_m: 100, gear: 12, gear_ratio: 1.4,
  applied_grade_pct: 0, target_torque_nm: null, target_power_w: null }
const page = { sessions: [session], next_offset: null, recording_error: false }
const detail = { session, preview: [sample], preview_reduced: true }
const response = (data: unknown, status = 200) => ({ ok: status < 400, json: async () => data })

describe('training history', () => {
  it('shows an archive and read-only details with settings, charts and CSV link', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve(response(url.endsWith('/analysis') ? analysisFor(id, session.elapsed_s) : url.includes(id) ? detail : page))))
    render(<TrainingHistory />)
    expect(await screen.findByText('Testfahrt')).toBeVisible()
    expect(screen.getByText(/1,234 km/)).toBeVisible()
    expect(screen.getByText(/01:01:01/)).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: /Details zu/ }))
    expect(await screen.findByRole('link', { name: 'CSV herunterladen' })).toHaveAttribute('href', '/api/v1/history/' + id + '/csv')
    expect(screen.getByRole('img', { name: 'Leistungsverlauf über aktive Trainingszeit' })).toBeVisible()
    expect(screen.getByText(/Feste Einstellungen/)).toHaveTextContent('75 kg')
    expect(screen.getByText(/Vorschau auf höchstens/)).toBeVisible()
  })
  it('keeps active CSV unavailable and reports incomplete recording', async () => {
    const active = { ...session, status: 'active', ended_at: null }
    vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve(response(url.includes(id)
      ? { ...detail, session: active } : { ...page, sessions: [active], recording_error: true }))))
    render(<TrainingHistory />)
    expect(await screen.findByRole('alert')).toHaveTextContent('nicht vollständig gespeichert')
    fireEvent.click(screen.getByRole('button', { name: /Details zu/ }))
    expect(await screen.findByText('CSV und FIT sind nach Abschluss der Fahrt verfügbar.')).toBeVisible()
    expect(screen.queryByRole('link', { name: 'CSV herunterladen' })).not.toBeInTheDocument()
  })
  it('pages explicitly and can retry a safe server error', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(response({ ...page, next_offset: 25 }))
      .mockResolvedValueOnce(response({ detail: { message: 'Historie vorübergehend gesperrt.' } }, 503))
      .mockResolvedValue(response({ ...page, sessions: [] }))
    vi.stubGlobal('fetch', fetch)
    render(<TrainingHistory />)
    await screen.findByText('Testfahrt')
    fireEvent.click(screen.getByRole('button', { name: 'Weitere Trainingseinheiten' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('vorübergehend gesperrt')
    fireEvent.click(screen.getByRole('button', { name: 'Historie aktualisieren' }))
    expect(await screen.findByText('Noch keine Trainingseinheiten aufgezeichnet.')).toBeVisible()
    expect(fetch.mock.calls[1][0]).toContain('offset=25')
  })
  it('aborts pending reads on unmount', async () => {
    let signal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn((_url, options) => { signal = options.signal; return new Promise(() => {}) }))
    const view = render(<TrainingHistory />)
    await waitFor(() => expect(signal).toBeDefined())
    view.unmount()
    expect(signal!.aborted).toBe(true)
  })
  it('breaks lines at missing data and paused states, preserving true zero values', () => {
    const view = render(<HistoryChart samples={[sample, { ...sample, sequence: 2, elapsed_s: 2, power_w: null },
      { ...sample, sequence: 3, elapsed_s: 3, power_w: 0 }]} field="power_w" title="Leistung" unit="W" />)
    const d = view.container.querySelector('.history-line')!.getAttribute('d')!
    expect(d.match(/M/g)).toHaveLength(2)
    expect(d).not.toContain('L')
    expect(view.container.querySelectorAll('circle')).toHaveLength(2)
    view.rerender(<HistoryChart samples={[{ ...sample, state: 'paused' }]} field="power_w" title="Leistung" unit="W" />)
    expect(screen.getByText('Keine gültigen Verlaufswerte vorhanden.')).toBeVisible()
  })
  it.each([{ ...session, trainer_type: 'real' }, { ...session, distance_m: NaN }, { ...session, settings: {} },
    { ...session, last_sequence: 100001 }, { ...session, gearbox: { ratios: [], start_gear: 12 } },
    { ...session, started_at: '2026-11-27' }])('rejects malformed history lists', async value => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...page, sessions: [value] })))
    await expect(listHistory(0, new AbortController().signal)).rejects.toThrow('Ungültige Historienantwort')
  })
  it('rejects reordered detail points and a mismatched identity', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response({ ...detail, preview: [sample, sample] }))
      .mockResolvedValue(response({ ...detail, session: { ...session, id: '22222222-2222-4222-8222-222222222222' } })))
    await expect(loadHistory(id, new AbortController().signal)).rejects.toThrow('Ungültige Trainingsdetails')
    await expect(loadHistory(id, new AbortController().signal)).rejects.toThrow('Ungültige Trainingsdetails')
  })
})

it('breaks pulse traces at missing old fields and pauses without invented zero pulse', () => {
  const view = render(<HistoryChart samples={[{ ...sample, heart_rate_bpm: 120 },
    { ...sample, sequence: 2, elapsed_s: 2 },
    { ...sample, sequence: 3, elapsed_s: 3, heart_rate_bpm: 130 },
    { ...sample, sequence: 4, elapsed_s: 3, state: 'paused', heart_rate_bpm: 180 },
    { ...sample, sequence: 5, elapsed_s: 4, heart_rate_bpm: 125 }]}
    field="heart_rate_bpm" title="Herzfrequenzverlauf" unit="bpm" />)
  const path = view.container.querySelector('.history-line')!.getAttribute('d')!
  expect(path.match(/M/g)).toHaveLength(3)
  expect(path).not.toContain('L')
  expect(view.container.querySelectorAll('circle')).toHaveLength(3)
})
