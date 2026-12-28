import { act, within, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel, { type TrainingCandidate } from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, prepareTraining, prepareSavedTraining, trainingAction, trainingProfile } from '../src/api/sessions'
import { profile } from './profileFixture'
import { subscribeLive } from '../src/api/live'
import { pausedSession, readySession, runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(),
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

describe('program version (#162)', () => {
  it('shows the build version directly below RouteRide in the header', async () => {
    render(<Panel candidate={null} />)
    const brand = screen.getByRole('heading', { level: 1, name: 'RouteRide' }).closest('.app-brand')!
    expect(brand).toHaveClass('app-brand')
    expect(brand.querySelector('.app-version')).toHaveTextContent(/^Version \S+/)
    expect(brand.querySelector('.app-version')).toHaveTextContent('Version Entwicklung')
    await waitFor(() => expect(currentSession).toHaveBeenCalled())
  })
})

async function openImport() {
  fireEvent.click(screen.getByRole('button', { name: 'Strecke importieren' }))
  fireEvent.click(screen.getByRole('button', { name: 'Zurück zum Training' }))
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
    const button = await screen.findByRole('button', { name: 'Zusammenfassung' })
    fireEvent.click(button)
    const dialog = screen.getByRole('dialog', { name: 'Zusammenfassung' })
    await waitFor(() => expect(dialog).toHaveTextContent('Durchschnittsleistung'))
    expect(trainingAction).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Zusammenfassung schließen' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('opens the summary once when the watched ride reaches its goal (#176)', async () => {
    const riding = { ...runningSession, recording_status: 'recording' as const }
    vi.mocked(currentSession).mockResolvedValue(riding)
    const { analysisFor } = await import('./analysisFixture')
    vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve({ ok: true, status: 200,
      json: async () => ({ ...analysisFor(riding.id, riding.elapsed_s), trainer_type: 'mock' }) })))
    render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const ended = { ...riding, state: 'finished' as const, reason: 'completed', recording_status: 'saved' as const }
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0](ended) })
    const dialog = await screen.findByRole('dialog', { name: 'Zusammenfassung' })
    expect(await within(dialog).findByRole('link', { name: 'Als PDF speichern' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Zusammenfassung schließen' }))
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0]({ ...ended }) })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument() // only once
  })

  it('shows live sensors and a separate approximate original power, hiding sensors when stale', async () => {
    const first = { ...runningSession, heart_rate_bpm: 123, original_power_w: 182.4 }
    vi.mocked(currentSession).mockResolvedValue(first)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const value = (label: string) => [...container.querySelectorAll('.main-metrics > div')]
      .find(el => el.querySelector('dt')?.textContent === label)!.querySelector('dd')!
    expect(value('Trittfrequenz')).toHaveTextContent('80 U/min')
    expect(value('Leistung')).toHaveTextContent('150 W')
    expect(value('Herzfrequenz')).toHaveTextContent('123,0 bpm')
    expect(value('Originalleistung (geschätzt)')).toHaveTextContent('≈ 182 W')
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0]({ ...first, power_w: 149.6, cadence_rpm: 64.1, elevation_m: 312.9, grade_pct: 8.14 }) })
    // Power, cadence and elevation as whole numbers; grade keeps one decimal.
    expect(value('Leistung')).toHaveTextContent(/^150 W/)
    expect(value('Trittfrequenz')).toHaveTextContent('64 U/min')
    expect(value('Höhe')).toHaveTextContent('313 m')
    expect(value('Steigung')).toHaveTextContent('8,1 %')
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0]({ ...first, heart_rate_bpm: null, original_power_w: null }) })
    expect(value('Herzfrequenz')).toHaveTextContent('Unbekannt')
    expect(value('Originalleistung (geschätzt)')).toHaveTextContent('Unbekannt')
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(value('Leistung')).toHaveTextContent('Unbekannt')
    expect(value('Trittfrequenz')).toHaveTextContent('Unbekannt')
  })

  it('shows speed and power in bold with the averages below in the same cell (#175, #188)', async () => {
    const first = { ...runningSession, average_speed_mps: 25.1 / 3.6, average_power_w: 165 }
    vi.mocked(currentSession).mockResolvedValue(first)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const value = (label: string) => [...container.querySelectorAll('.main-metrics > div')]
      .find(el => el.querySelector('dt')?.textContent === label)!.querySelector('dd')!
    expect(value('Geschwindigkeit')).toHaveTextContent(/^14,4 km\/h Ø 25,1 km\/h$/)
    expect(value('Leistung')).toHaveTextContent(/^150 W Ø 165 W$/)
    for (const label of ['Geschwindigkeit', 'Leistung']) {
      expect(value(label).querySelector('.metric-strong')).toHaveTextContent(/^\d+(,\d)? (km\/h|W)$/)
      expect(value(label).querySelector('.metric-strong .metric-average')).toBeNull()
      expect(value(label).querySelector(':scope > .metric-average')).toHaveTextContent(/^Ø /)
    }
    expect(value('Trittfrequenz').querySelector('.metric-strong')).toBeNull()
    expect([...container.querySelectorAll('.live-metrics > .metric-tile dt')].map(n => n.textContent))
      .toEqual(['Leistung', 'Geschwindigkeit', 'Trittfrequenz', 'Steigung', 'Höhe', 'Herzfrequenz'])
    expect(container.querySelectorAll('.main-metrics > div')).toHaveLength(14)
    // Power missing for a moment: the current value is unknown, the average stays.
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][0]({ ...first, power_w: null, average_speed_mps: null }) })
    expect(value('Leistung')).toHaveTextContent(/^Unbekannt Ø 165 W$/)
    expect(value('Geschwindigkeit')).toHaveTextContent(/^14,4 km\/h$/)
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(value('Leistung')).toHaveTextContent(/^Unbekannt$/)
  })

  it('shows the expected arrival time next to the training time (#189, #203)', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 11, 20, 13, 0, 0))
    try {
      const first = { ...runningSession, remaining_m: 9000, expected_remaining_s: 5400 }
      vi.mocked(currentSession).mockResolvedValue(first)
      const { container } = render(<Panel candidate={null} />)
      await screen.findByText('Training läuft', { exact: true })
      const cells = [...container.querySelectorAll('.main-metrics > div')]
      const index = cells.findIndex(el => el.querySelector('dt')?.textContent === 'Erwartete Ankunft')
      expect(cells[index - 1].querySelector('dt')).toHaveTextContent('Trainingszeit')
      expect(cells[index].querySelector('dt')).not.toHaveAttribute('data-source')
      expect(cells[index]).toHaveClass('metric-arrival')
      const value = () => cells[index].querySelector('dd')!
      expect(value()).toHaveTextContent(/^14:30 Uhr$/)
      const emit = vi.mocked(subscribeLive).mock.calls[0][0]
      await act(async () => { emit({ ...first, expected_remaining_s: null }) })
      expect(value()).toHaveTextContent(/^Unbekannt$/)
      await act(async () => { emit({ ...first, remaining_m: 0, expected_remaining_s: 0 }) })
      expect(value()).toHaveTextContent(/^Ziel erreicht$/)
      await act(async () => { emit({ ...first }) })
      await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
      expect(value()).toHaveTextContent(/^Unbekannt$/)
    } finally { vi.useRealTimers() }
  })

  it('rounds only the four main distances', async () => {
    const first = { ...runningSession, length_m: 10000, distance_m: 2678.94, remaining_m: 7321.06,
      mock_inputs: { power_w: 150, cadence_rpm: 80, revision: 0 },
      original: { ...runningSession.original, status: 'available' as const, distance_m: 1234.56 } }
    vi.mocked(currentSession).mockResolvedValue(first)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const value = (label: string) => [...container.querySelectorAll('.main-metrics > div')]
      .find(el => el.querySelector('dt')?.textContent === label)!.querySelector('dd')!
    expect(value('Gefahrene Distanz')).toHaveTextContent('2,7 km')
    expect(value('Restdistanz')).toHaveTextContent('7,3 km')
    expect(value('Gefahrene Distanz der Originalfahrt')).toHaveTextContent('1,2 km')
    expect(value('Abstand zur Originalfahrt')).toHaveTextContent('+1,44 km')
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
    expect(gap).toHaveTextContent('−10 m')
    expect(gap).toHaveTextContent('Rückstand')
    const arrow = screen.getByRole('img', { name: 'Du gewinnst gegenüber der Originalfahrt' })
    expect(arrow).toHaveTextContent('↑')
    expect(arrow).toHaveStyle({ color: '#16a34a' })
    await act(async () => { emit({ ...first, distance_m: 10, elapsed_s: 12 }) })
    expect(screen.getByRole('img', { name: 'Du verlierst gegenüber der Originalfahrt' })).toHaveStyle({ color: '#dc2626' })
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(gap).toHaveTextContent('Unbekannt')
    expect(gap.querySelector('.comparison-trend')).toBeNull()
    await act(async () => { emit({ ...first, distance_m: 35, elapsed_s: 13 }) })
    expect(gap.querySelector('.comparison-trend')).toHaveAccessibleName('Trend noch nicht verfügbar')
    expect(document.querySelectorAll('.main-metrics > div')).toHaveLength(14)
  })
  it('colours the stretch between Original and Du green when ahead and red when behind', async () => {
    const first = { ...runningSession, distance_m: 724, elapsed_s: 10,
      original: { ...runningSession.original, status: 'available' as const, distance_m: 0 } }
    vi.mocked(currentSession).mockResolvedValue(first)
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const left = (selector: string) => parseFloat((container.querySelector(selector) as HTMLElement).style.left)
    const span = () => container.querySelector('.gap-span') as HTMLElement | null
    expect(span()).toHaveClass('gap-span-ahead')
    expect(parseFloat(span()!.style.left)).toBeCloseTo(left('.gap-original'))
    expect(parseFloat(span()!.style.left) + parseFloat(span()!.style.width)).toBeCloseTo(left('.gap-training'))
    const emit = vi.mocked(subscribeLive).mock.calls[0][0]
    await act(async () => { emit({ ...first, distance_m: 100, original: { ...first.original, distance_m: 400 }, elapsed_s: 11 }) })
    expect(span()).toHaveClass('gap-span-behind')
    expect(parseFloat(span()!.style.left)).toBeCloseTo(left('.gap-training'))
    expect(parseFloat(span()!.style.left) + parseFloat(span()!.style.width)).toBeCloseTo(left('.gap-original'))
    await act(async () => { emit({ ...first, distance_m: 400, original: { ...first.original, distance_m: 400 }, elapsed_s: 12 }) })
    expect(span()).toBeNull()
  })
  it('shows the gear without on-screen shift buttons (#173)', async () => {
    vi.mocked(currentSession).mockResolvedValue(readySession)
    render(<Panel candidate={null} />)
    expect(await screen.findByLabelText('Aktueller Gang')).toHaveTextContent('Gang 12 / 24')
    expect(screen.queryByRole('button', { name: /Gang (hoch|herunter)schalten/ })).not.toBeInTheDocument()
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
    expect([...document.querySelectorAll('.progress-metrics dd')].map(n => n.textContent))
      .toEqual(['0,0 km', '0,1 km', '00:00:03', 'Unbekannt'])
    expect(document.querySelectorAll('.main-metrics > div')).toHaveLength(14)
  })

  it('restores an active session without uploading its file again', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    vi.mocked(trainingAction).mockResolvedValue(pausedSession)
    render(<Panel candidate={null} />)
    expect(await screen.findByText('Training läuft', { exact: true })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(await screen.findByText('Pausiert', { exact: true })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Fortsetzen' })).toHaveAttribute('aria-disabled', 'false'))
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

  it('shows zero power and unknown cadence', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...runningSession, power_w: 0, cadence_rpm: null })
    const { container } = render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const value = (label: string) => [...container.querySelectorAll('dl > div')]
      .find(el => el.querySelector('dt')?.textContent === label)?.querySelector('dd')?.textContent
    expect(value('Leistung')).toBe('0 W')
    expect(value('Trittfrequenz')).toBe('Unbekannt')
    expect(value('Geschwindigkeit')).toBe('14,4 km/h')
  })

  it('marks a lost stream stale, hides values and keeps pause/stop available without resuming', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    await act(async () => { vi.mocked(subscribeLive).mock.calls[0][1]() })
    expect(screen.getByText('Daten nicht aktuell')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Training beenden' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Training starten' })).not.toBeInTheDocument()
    expect(screen.getAllByText('Unbekannt').length).toBeGreaterThan(4)
    expect(screen.getByRole('progressbar', { name: 'Streckenfortschritt' })).toHaveAttribute('aria-valuetext', 'Unbekannt')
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
      await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
      expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
      expect(screen.getByRole('button', { name: 'Training starten' })).toHaveAttribute('title', expect.stringMatching(/Messwerte fehlen oder sind zu alt/))
    } finally { vi.useRealTimers() }
  })
})
