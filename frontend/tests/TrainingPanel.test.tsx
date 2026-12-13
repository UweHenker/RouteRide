import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel, { type TrainingCandidate } from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, prepareTraining, prepareSavedTraining, trainingAction, trainingProfile, trainingGear, configureGearbox, configureLoadMode, configureMockInputs } from '../src/api/sessions'
import { profile } from './profileFixture'
import { subscribeLive } from '../src/api/live'
import { pausedSession, readySession, runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(),
  trainingGear: vi.fn(), configureGearbox: vi.fn(), configureLoadMode: vi.fn(), configureMockInputs: vi.fn(),
}))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))
const candidate = { file: new File(['<gpx/>'], 'test.gpx'), profile }
function Panel({ candidate }: { candidate: TrainingCandidate | null }) {
  const feed = useLiveSession()
  return <TrainingPanel candidate={candidate} feed={feed} />
}

beforeEach(() => {
  vi.mocked(subscribeLive).mockClear()
  vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile)
  vi.mocked(currentSession).mockReset().mockResolvedValue(null)
  vi.mocked(prepareTraining).mockReset().mockResolvedValue(readySession)
  vi.mocked(trainingAction).mockReset().mockResolvedValue(runningSession)
})

async function openImport() {
  fireEvent.click(screen.getByRole('button', { name: 'Strecke importieren' }))
  fireEvent.click(screen.getByRole('button', { name: 'Zurück zum Training' }))
}
async function openSettings() {
  fireEvent.click(screen.getByRole('button', { name: 'Einstellungen' }))
}
async function prepare() {
  await openImport()
  const button = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
  await waitFor(() => expect(button).toBeEnabled())
  fireEvent.click(button)
  await screen.findByText('Bereit', { exact: true })
}

describe('training controls', () => {
  it('explains a gear preparation failure and requires a fresh trainer selection before retry', async () => {
    const first = { id: '66666666-1111-4444-8888-111111111111', name: 'KICKR CORE 809F', kind: 'ble_gear' }
    const next = { ...first, id: '77777777-1111-4444-8888-111111111111' }
    const scan = vi.fn().mockResolvedValueOnce({ devices: [first] }).mockResolvedValueOnce({ devices: [next] })
    vi.stubGlobal('fetch', vi.fn(async (url: string) => ({
      ok: true, json: () => url.endsWith('/scan') ? scan() : Promise.resolve({ bluetooth_enabled: true }),
    })))
    const fault = { ...readySession, state: 'fault' as const, trainer_type: 'ble_gear' as const,
      reason: 'ftms_power_range_incompatible', telemetry_ready: false }
    vi.mocked(prepareTraining).mockResolvedValueOnce(fault)
    render(<Panel candidate={candidate} />)
    await openImport()
    fireEvent.click(screen.getByText('Virtuelle Schaltung mit Trainerlast', { selector: 'summary' }))
    fireEvent.click(screen.getByRole('button', { name: 'Trainer für virtuelle Schaltung suchen' }))
    const trainer = screen.getByLabelText('Trainer für die nächste Fahrt')
    await screen.findByRole('option', { name: 'KICKR CORE 809F · Schaltung mit Trainerlast' })
    fireEvent.change(trainer, { target: { value: first.id } })
    const prepareButton = screen.getByRole('button', { name: 'Training vorbereiten' })
    await waitFor(() => expect(prepareButton).toBeEnabled())
    fireEvent.click(prepareButton)
    expect(await screen.findByText(/Er muss bei 0 W beginnen/)).toBeInTheDocument()
    expect(prepareButton).toBeDisabled()
    expect(screen.queryByRole('option', { name: 'KICKR CORE 809F · Schaltung mit Trainerlast' })).toBeNull()
    expect(prepareTraining).toHaveBeenNthCalledWith(1, candidate.file, 0, 0, expect.any(AbortSignal), first.id)
    expect(trainingAction).not.toHaveBeenCalled()

    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Trainer erneut auswählen' }))
    fireEvent.click(screen.getByRole('button', { name: 'Trainer für virtuelle Schaltung suchen' }))
    await screen.findByRole('option', { name: 'KICKR CORE 809F · Schaltung mit Trainerlast' })
    fireEvent.change(screen.getByLabelText('Trainer für die nächste Fahrt'), { target: { value: next.id } })
    fireEvent.click(screen.getByRole('button', { name: 'Training vorbereiten' }))
    expect(await screen.findByText('Bereit', { exact: true })).toBeInTheDocument()
    expect(prepareTraining).toHaveBeenNthCalledWith(2, candidate.file, 0, 0, expect.any(AbortSignal), next.id)
  })

  it('opens a read-only balance for a completed recorded ride without changing training', async () => {
    const ended = { ...runningSession, state: 'finished' as const, recording_status: 'saved' as const }
    vi.mocked(currentSession).mockResolvedValue(ended)
    const { analysisFor } = await import('./analysisFixture')
    vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve({ ok: true, status: 200,
      json: async () => ({ ...analysisFor(ended.id, ended.elapsed_s), trainer_type: 'mock' }) })))
    render(<Panel candidate={null} />)
    const button = await screen.findByRole('button', { name: 'Trainingsbilanz' })
    fireEvent.click(button)
    const dialog = screen.getByRole('dialog', { name: 'Trainingsbilanz' })
    await waitFor(() => expect(dialog).toHaveTextContent('Durchschnittsleistung'))
    expect(trainingAction).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Trainingsbilanz schließen' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('shows live sensors and a separate approximate original power, hiding sensors when stale', async () => {
    const first = { ...runningSession, heart_rate_bpm: 123, original_power_w: 182.4 }
    vi.mocked(currentSession).mockResolvedValue(first)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const value = (label: string) => [...container.querySelectorAll('.main-metrics > div')]
      .find(el => el.querySelector('dt')?.textContent === label)!.querySelector('dd')!
    expect(value('Trittfrequenz')).toHaveTextContent('80,0 U/min')
    expect(value('Leistung')).toHaveTextContent('150,0 W')
    expect(value('Herzfrequenz')).toHaveTextContent('123,0 bpm')
    expect(value('Originalleistung (geschätzt)')).toHaveTextContent('≈ 182 W')
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0]({ ...first, heart_rate_bpm: null, original_power_w: null }) })
    expect(value('Herzfrequenz')).toHaveTextContent('Unbekannt')
    expect(value('Originalleistung (geschätzt)')).toHaveTextContent('Unbekannt')
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(value('Leistung')).toHaveTextContent('Unbekannt')
    expect(value('Trittfrequenz')).toHaveTextContent('Unbekannt')
  })

  it('rounds only the four main distances and sends mock inputs through the shared guard', async () => {
    const first = { ...runningSession, length_m: 10000, distance_m: 2678.94, remaining_m: 7321.06,
      mock_inputs: { power_w: 150, cadence_rpm: 80, revision: 0 },
      original: { ...runningSession.original, status: 'available' as const, distance_m: 1234.56 } }
    vi.mocked(currentSession).mockResolvedValue(first)
    const changed = { ...first, mock_inputs: { power_w: 300, cadence_rpm: 100, revision: 1 } }
    vi.mocked(configureMockInputs).mockResolvedValue(changed)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const value = (label: string) => [...container.querySelectorAll('.main-metrics > div')]
      .find(el => el.querySelector('dt')?.textContent === label)!.querySelector('dd')!
    expect(value('Gefahrene Distanz')).toHaveTextContent('2,7 km')
    expect(value('Restdistanz')).toHaveTextContent('7,3 km')
    expect(value('Gefahrene Distanz der Originalfahrt')).toHaveTextContent('1,2 km')
    expect(value('Abstand zur Originalfahrt')).toHaveTextContent('+1,44 km')
    fireEvent.click(screen.getByRole('button', { name: 'Werkzeuge' }))
    fireEvent.click(screen.getByRole('button', { name: 'Mock-Trainer' }))
    fireEvent.click(screen.getByRole('button', { name: 'Schneller · 300 W' }))
    await waitFor(() => expect(configureMockInputs).toHaveBeenCalledWith(first.id,
      { power_w: 300, cadence_rpm: 100 }, expect.any(AbortSignal)))
    expect(trainingAction).not.toHaveBeenCalled()
    expect(first.distance_m).toBe(2678.94)
  })


  it('shows the trend in the gap metric and clears it when the stream is stale', async () => {
    const first = { ...runningSession, distance_m: 20, elapsed_s: 10,
      original: { ...runningSession.original, status: 'available' as const, distance_m: 40 } }
    vi.mocked(currentSession).mockResolvedValue(first)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const gap = [...container.querySelectorAll('.main-metrics > div')]
      .find(el => el.querySelector('dt')?.textContent === 'Abstand zur Originalfahrt')!
    expect(gap.querySelector('.comparison-trend')).toHaveAccessibleName('Trend noch nicht verfügbar')
    const emit = vi.mocked(subscribeLive).mock.calls[0][0]
    await act(async () => { emit({ ...first, distance_m: 30, elapsed_s: 11 }) })
    expect(gap).toHaveTextContent('−0,01 km')
    expect(gap).toHaveTextContent('Rückstand')
    const arrow = screen.getByRole('img', { name: 'Du gewinnst gegenüber der Originalfahrt' })
    expect(arrow).toHaveTextContent('↑')
    expect(arrow).toHaveStyle({ color: '#15803d' })
    await act(async () => { emit({ ...first, distance_m: 10, elapsed_s: 12 }) })
    expect(screen.getByRole('img', { name: 'Du verlierst gegenüber der Originalfahrt' })).toHaveStyle({ color: '#b91c1c' })
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(gap).toHaveTextContent('Unbekannt')
    expect(gap.querySelector('.comparison-trend')).toBeNull()
    await act(async () => { emit({ ...first, distance_m: 35, elapsed_s: 13 }) })
    expect(gap.querySelector('.comparison-trend')).toHaveAccessibleName('Trend noch nicht verfügbar')
    expect(document.querySelectorAll('.main-metrics > div')).toHaveLength(12)
  })
  it('changes load mode through the shared training command guard', async () => {
    vi.mocked(currentSession).mockResolvedValue(readySession)
    vi.mocked(configureLoadMode).mockResolvedValue({ ...readySession,
      gear: { ...readySession.gear, load_strategy: 'mock_gear' },
      load: { ...readySession.load, mode: 'mock_gear' } })
    render(<Panel candidate={null} />)
    await screen.findByText('Bereit', { exact: true })
    await openSettings()
    fireEvent.change(await screen.findByLabelText('Lastmodus dieser Einheit'), { target: { value: 'mock_gear' } })
    await waitFor(() => expect(screen.getByLabelText('Lastmodus dieser Einheit')).toHaveValue('mock_gear'))
    expect(configureLoadMode).toHaveBeenCalledWith(readySession.id, 'mock_gear', expect.any(AbortSignal))
  })

  it('serializes a gear command through the same feed guard as training actions', async () => {
    vi.mocked(currentSession).mockResolvedValue(readySession)
    vi.mocked(trainingGear).mockResolvedValue({ ...readySession, gear: { ...readySession.gear, number: 13 } })
    render(<Panel candidate={null} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Einen Gang hochschalten' }))
    expect(await screen.findByText('Gang 13 / 24')).toBeInTheDocument()
    expect(trainingGear).toHaveBeenCalledWith(readySession.id, { direction: 1 }, expect.any(AbortSignal))
    expect(configureGearbox).not.toHaveBeenCalled()
  })

  it('prepares a library route without retaining the original browser file', async () => {
    const routeId = '66666666-1111-4444-8888-111111111111'
    vi.mocked(prepareSavedTraining).mockResolvedValue({ ...readySession, route_id: routeId })
    render(<Panel candidate={{ routeId, profile }} />)
    await prepare()
    expect(prepareSavedTraining).toHaveBeenCalledWith(routeId, 0, 0, expect.any(AbortSignal))
    expect(prepareTraining).not.toHaveBeenCalled()
  })

  it('only prepares after a user action and passes explicit segment indices', async () => {
    render(<Panel candidate={candidate} />)
    expect(prepareTraining).not.toHaveBeenCalled()
    expect(trainingAction).not.toHaveBeenCalled()
    await prepare()
    expect(prepareTraining).toHaveBeenCalledWith(candidate.file, 0, 0, expect.any(AbortSignal))
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Training starten' }))
    expect(await screen.findByText('Training läuft', { exact: true })).toBeInTheDocument()
    expect(trainingAction).toHaveBeenCalledWith('training-1', 'start', expect.any(AbortSignal))
    expect(screen.getByText('0,0 km')).toBeInTheDocument()
    expect(screen.getByText('0,1 km')).toBeInTheDocument()
    expect(screen.getByText('00:00:03')).toBeInTheDocument()
    expect(document.querySelectorAll('.main-metrics > div')).toHaveLength(12)
  })

  it('restores an active session without uploading its file again', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    vi.mocked(trainingAction).mockResolvedValue(pausedSession)
    render(<Panel candidate={null} />)
    expect(await screen.findByText('Training läuft', { exact: true })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(await screen.findByText('Pausiert', { exact: true })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Fortsetzen' })).toBeEnabled()
    expect(prepareTraining).not.toHaveBeenCalled()
  })

  it('waits for fresh power and never offers automatic recovery from fault', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...readySession, telemetry_ready: false, power_w: null })
    const { unmount } = render(<Panel candidate={candidate} />)
    await screen.findByText('Bereit', { exact: true })
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    unmount()
    vi.mocked(currentSession).mockResolvedValue({ ...readySession, state: 'fault',
      reason: 'connection_lost', telemetry_ready: false, stop_confirmed: false })
    render(<Panel candidate={candidate} />)
    await screen.findByText('Fehler', { exact: true })
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    expect(screen.getByText('Stop wurde nicht bestätigt.')).toBeInTheDocument()
    expect(trainingAction).not.toHaveBeenCalled()
  })

  it('rejects unusable segment previews and permits retry after preparation failure', async () => {
    const data = structuredClone(profile)
    data.segments[0].points[0].elevation_m = null
    const { unmount } = render(<Panel candidate={{ ...candidate, profile: data }} />)
    await openImport()
    expect(screen.getByRole('button', { name: 'Mock-Training vorbereiten' })).toBeDisabled()
    unmount()
    vi.mocked(prepareTraining).mockRejectedValueOnce(new Error('Upload fehlgeschlagen.'))
    render(<Panel candidate={candidate} />)
    await openImport()
    const button = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
    await waitFor(() => expect(button).toBeEnabled())
    fireEvent.click(button)
    expect(await screen.findByRole('alert')).toHaveTextContent('Upload fehlgeschlagen.')
    fireEvent.click(button)
    await screen.findByText('Bereit', { exact: true })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('does not let an older stream overwrite a completed pause command', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    vi.mocked(trainingAction).mockResolvedValue(pausedSession)
    render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const oldFrame = vi.mocked(subscribeLive).mock.calls[0][0]
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    await screen.findByText('Pausiert', { exact: true })
    await act(async () => { oldFrame(runningSession) })
    expect(screen.getByText('Pausiert', { exact: true })).toBeInTheDocument()
  })

  it('aborts pending preparation and prevents duplicate requests on unmount', async () => {
    vi.mocked(prepareTraining).mockImplementation(() => new Promise(() => {}))
    const { unmount } = render(<Panel candidate={candidate} />)
    await openImport()
    const button = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
    await waitFor(() => expect(button).toBeEnabled())
    fireEvent.click(button)
    expect(button).toBeDisabled()
    expect(prepareTraining).toHaveBeenCalledTimes(1)
    const signal = vi.mocked(prepareTraining).mock.calls[0][3]
    unmount()
    expect(signal.aborted).toBe(true)
  })

  it('shows zero power, unknown cadence and a distinct trainer speed', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...runningSession, power_w: 0, cadence_rpm: null })
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    await openSettings()
    const value = (label: string) => [...container.querySelectorAll('dl > div')]
      .find(el => el.querySelector('dt')?.textContent === label)?.querySelector('dd')?.textContent
    expect(value('Leistung')).toBe('0,0 W')
    expect(value('Trittfrequenz')).toBe('Unbekannt')
    expect(value('Geschwindigkeit')).toBe('14,4 km/h')
    expect(value('Trainer-Geschwindigkeit')).toBe('18,0 km/h')
  })

  it('marks a lost stream stale, hides values and keeps pause/stop available without resuming', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(screen.getByText('Daten nicht aktuell')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Training beenden' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    expect(screen.getAllByText('Unbekannt').length).toBeGreaterThan(4)
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0](pausedSession) })
    expect(screen.getByText('Pausiert', { exact: true })).toBeInTheDocument()
    expect(trainingAction).not.toHaveBeenCalled()
  })

  it('never lets late bootstrap state replace a newer live frame', async () => {
    let resolveRest: ((state: typeof readySession) => void) | undefined
    vi.mocked(currentSession).mockImplementationOnce(() => new Promise(resolve => { resolveRest = resolve }))
    render(<Panel candidate={null} />)
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0](runningSession) })
    await screen.findByText('Training läuft', { exact: true })
    await act(async () => { resolveRest?.(readySession) })
    expect(screen.getByText('Training läuft', { exact: true })).toBeInTheDocument()
  })

  it('ages telemetry locally and disables start when the sample has expired', async () => {
    vi.useFakeTimers()
    try {
      vi.mocked(currentSession).mockResolvedValue({ ...readySession, sample_age_s: 4 })
      render(<Panel candidate={null} />)
      await act(async () => { await Promise.resolve() })
      expect(screen.getByRole('button', { name: 'Training starten' })).toBeEnabled()
      await openSettings()
      await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
      expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
      expect(screen.getByText(/6,0 s \(veraltet\)/)).toBeInTheDocument()
    } finally { vi.useRealTimers() }
  })
})
