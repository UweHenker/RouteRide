import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import TrainingAnalysis from '../src/components/TrainingAnalysis'
import { loadAnalysis, validAnalysis } from '../src/api/analysis'
import { analysisFor, analysisId } from './analysisFixture'
const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status })
afterEach(() => vi.unstubAllGlobals())
test('shows time-weighted results, coverage, mechanical units and explicit source', async () => {
  vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(response(analysisFor()))))
  render(<TrainingAnalysis sessionId={analysisId} />)
  expect(await screen.findByText('150,0 W')).toBeVisible()
  expect(screen.getByText('80,0 U/min')).toBeVisible()
  expect(screen.getByText('120,0 bpm')).toBeVisible()
  expect(screen.getByText('145,0 bpm')).toBeVisible()
  expect(screen.getByText('1,5 kJ')).toBeVisible()
  expect(screen.getByText(/Erfasst: 5,0 s · 50,0 %/)).toBeVisible()
  expect(screen.getByText(/simulierte Messwerte/)).toBeVisible()
})
test('unknown pulse and work remain unknown, partial recording is visible', async () => {
  const data = { ...analysisFor(), heart_rate: { average: null, measured_s: 0, coverage_pct: 0 }, max_heart_rate_bpm: null,
    power: { average: null, measured_s: 0, coverage_pct: 0 }, work_kj: null, recording_incomplete: true }
  vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(response(data))))
  render(<TrainingAnalysis sessionId={analysisId} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Aufzeichnung unvollständig')
  expect(screen.getAllByText('Unbekannt')).toHaveLength(4)
})
test('waits for terminal persistence before showing a report', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(response({ detail: { code: 'history_not_found' } }, 404))
    .mockResolvedValueOnce(response({ detail: { code: 'analysis_pending' } }, 409))
    .mockResolvedValueOnce(response(analysisFor()))
  vi.stubGlobal('fetch', fetch)
  render(<TrainingAnalysis sessionId={analysisId} />)
  expect(await screen.findByText('1,5 kJ', {}, { timeout: 2000 })).toBeVisible()
  expect(fetch).toHaveBeenCalledTimes(3)
})
test('can retry storage errors without presenting old values', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response({ detail: { message: 'Speicher gesperrt.' } }, 503))
    .mockResolvedValueOnce(response(analysisFor())))
  render(<TrainingAnalysis sessionId={analysisId} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Speicher gesperrt.')
  fireEvent.click(screen.getByText('Bilanz erneut laden'))
  expect(await screen.findByText('1,5 kJ')).toBeVisible()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
test('session changes abort old requests and ignore late results', async () => {
  const other = '22222222-2222-4222-8222-222222222222'
  let resolveOld: (value: Response) => void = () => {}
  let oldSignal: AbortSignal | undefined
  vi.stubGlobal('fetch', vi.fn().mockImplementationOnce((_url, options) => {
    oldSignal = options.signal; return new Promise<Response>(resolve => { resolveOld = resolve })
  }).mockResolvedValueOnce(response({ ...analysisFor(other), work_kj: 3, power: { average: 300, measured_s: 10, coverage_pct: 100 } })))
  const view = render(<TrainingAnalysis sessionId={analysisId} />)
  await waitFor(() => expect(oldSignal).toBeDefined())
  view.rerender(<TrainingAnalysis sessionId={other} />)
  expect(oldSignal!.aborted).toBe(true)
  expect(await screen.findByText('3,0 kJ')).toBeVisible()
  await act(async () => { resolveOld(response(analysisFor())) })
  expect(screen.queryByText('1,5 kJ')).not.toBeInTheDocument()
})
test('validates identity, finite values, coverage and work consistency', async () => {
  const good = analysisFor()
  expect(validAnalysis(good, analysisId)).toBe(true)
  for (const value of [{ ...good, session_id: 'other' }, { ...good, active_s: NaN }, { ...good, work_kj: 2 },
    { ...good, power: { ...good.power, measured_s: 20 } }, { ...good, max_heart_rate_bpm: 255 }]) {
    expect(validAnalysis(value, analysisId)).toBe(false)
  }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...good, session_id: 'other' })))
  await expect(loadAnalysis(analysisId, new AbortController().signal)).rejects.toThrow('Ungültige Trainingsbilanz')
})

test('summary shows time, distance, average speed, ascent and cadence with a PDF download (#176)', async () => {
  vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(response({ ...analysisFor(analysisId, 3725), trainer_type: 'ble_gear' }))))
  render(<TrainingAnalysis sessionId={analysisId} />)
  const summary = await screen.findByRole('region', { name: 'Zusammenfassung' })
  const value = (label: string) => [...summary.querySelectorAll('dl > div')].find(el => el.querySelector('dt')?.textContent === label)!.querySelector('dd')!.textContent
  expect(value('Trainingszeit')).toBe('1:02:05')
  expect(value('Distanz')).toBe('260,8 km')
  expect(value('Ø Geschwindigkeit')).toBe('252,0 km/h')
  expect(value('Höhenmeter')).toBe('12 m')
  expect(value('Ø Trittfrequenz')).toBe('80 U/min')
  const pdf = screen.getByRole('link', { name: 'Als PDF speichern' })
  expect(pdf).toHaveAttribute('href', `/api/v1/history/${analysisId}/summary.pdf`)
  expect(pdf).toHaveAttribute('download')
  expect(screen.queryByText(/simulierte Messwerte/)).not.toBeInTheDocument() // a real trainer
})

test('rejects an average speed that does not match distance and time', () => {
  const good = analysisFor()
  expect(validAnalysis(good, analysisId)).toBe(true)
  for (const broken of [{ ...good, average_speed_mps: 71 }, { ...good, distance_m: -1 }, { ...good, ascent_m: -2 },
    { ...analysisFor(analysisId, 0), average_speed_mps: 3 }]) {
    expect(validAnalysis(broken, analysisId)).toBe(false)
  }
})
