import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, trainingAction, trainingProfile } from '../src/api/sessions'
import { saveTraining, exitApplication } from '../src/api/application'
import { pausedSession, readySession, recordedSession, runningSession } from './trainingFixture'
import { profile } from './profileFixture'
vi.mock('../src/api/sessions', () => ({ currentSession: vi.fn(), trainingProfile: vi.fn(), trainingAction: vi.fn(),
  prepareTraining: vi.fn(), prepareSavedTraining: vi.fn() }))
vi.mock('../src/api/application', () => ({ saveTraining: vi.fn(), exitApplication: vi.fn() }))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))
function Panel() { const feed = useLiveSession(); return <TrainingPanel candidate={null} feed={feed} /> }
beforeEach(() => {
  vi.mocked(currentSession).mockReset().mockResolvedValue({ ...recordedSession, recording_status: 'recording' })
  vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile)
  vi.mocked(trainingAction).mockReset().mockResolvedValue(pausedSession)
  vi.mocked(saveTraining).mockReset().mockResolvedValue()
  vi.mocked(exitApplication).mockReset().mockResolvedValue(false)
  vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve({ ok: true, json: async () => url.includes('/settings')
    ? runningSession.settings : url.includes('/history') ? { sessions: [], next_offset: null, recording_error: false } : {} })))
})
describe('monochrome application shell', () => {
  it('shows the cockpit metrics and signed comparison (#204), keeping settings out of the main view', async () => {
    const { container } = render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    expect([...container.querySelectorAll('.main-metrics dt')].map(n => n.textContent)).toEqual([
      'Gefahrene Distanz', 'Restdistanz', 'Trainingszeit', 'Erwartete Ankunft',
      'Abstand zur Originalfahrt', 'Gefahrene Distanz der Originalfahrt', 'Ø Tempo der Originalfahrt', 'Originalleistung (geschätzt)',
      'Geschwindigkeit', 'Leistung', 'Trittfrequenz', 'Steigung', 'Höhe', 'Herzfrequenz',
    ])
    expect(screen.getByText('−30 m')).toBeInTheDocument()
    expect(screen.getByText('Rückstand')).toBeInTheDocument()
    expect(screen.queryByLabelText(/Fahrergewicht/)).not.toBeInTheDocument()
    expect(within(screen.getByRole('navigation', { name: 'Hauptmenü' })).getAllByRole('button').map(n => n.textContent))
      .toEqual(['Strecke importieren', 'Trainingshistorie', 'Einstellungen', 'Info', 'Beenden'])
  })
  it('keeps history in its own dialog and the diagnosis under settings', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Einstellungen' }))
    const settings = screen.getByRole('dialog', { name: 'Einstellungen' })
    expect(within(settings).queryByText(/Trainingshistorie|Testwerkzeuge/)).not.toBeInTheDocument()
    fireEvent.click(within(settings).getByRole('button', { name: 'Trainerdiagnose und Bericht' }))
    expect(screen.getByRole('dialog', { name: 'Trainerdiagnose und Bericht' })).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Trainerdiagnose und Bericht schließen' }))

    fireEvent.click(screen.getByRole('button', { name: 'Trainingshistorie' }))
    const history = screen.getByRole('dialog', { name: 'Trainingshistorie' })
    expect(await within(history).findByText('Noch keine Trainingseinheiten aufgezeichnet.')).toBeVisible()
    fireEvent.click(within(history).getByRole('button', { name: 'Trainingshistorie schließen' }))

    for (const name of ['Werkzeuge', 'Trainer prüfen', 'Mock-Trainer', 'Fahrphysik ausprobieren', 'Testwerkzeuge ohne Hardware']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    }
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('uses one button for start, pause and resume, beside stop and save (#258)', async () => {
    vi.mocked(currentSession).mockResolvedValue(readySession)
    vi.mocked(trainingAction).mockResolvedValueOnce(runningSession).mockResolvedValueOnce(pausedSession).mockResolvedValueOnce(runningSession)
    const { container } = render(<Panel />)
    const control = await screen.findByRole('button', { name: 'Training starten' })
    const unlocked = () => waitFor(() => expect(control).toHaveAttribute('aria-disabled', 'false'))
    await unlocked()
    expect(container.querySelectorAll('.training-actions button')).toHaveLength(3)
    expect(container.querySelectorAll('.training-actions .media-icon')).toHaveLength(3)
    expect(control).toHaveTextContent('Start')
    expect(control).toHaveAttribute('data-action', 'start')
    fireEvent.click(control)
    await screen.findByText('Training läuft', { exact: true })
    expect(screen.getByRole('button', { name: 'Pause' })).toBe(control)
    expect(control).toHaveAttribute('data-action', 'pause')
    await unlocked()
    fireEvent.click(control)
    await screen.findByText('Pausiert', { exact: true })
    expect(screen.getByRole('button', { name: 'Fortsetzen' })).toBe(control)
    expect(control).toHaveTextContent('Fortsetzen')
    await unlocked()
    fireEvent.click(control)
    await screen.findByText('Training läuft', { exact: true })
    expect(vi.mocked(trainingAction).mock.calls.map(c => c[1])).toEqual(['start', 'pause', 'resume'])
  })
  it('runs only the first of several quick clicks and keeps the keyboard focus (#258)', async () => {
    vi.mocked(currentSession).mockResolvedValue(readySession)
    let answer: ((state: typeof runningSession) => void) | undefined
    vi.mocked(trainingAction).mockImplementation(() => new Promise(resolve => { answer = resolve }))
    render(<Panel />)
    const control = await screen.findByRole('button', { name: 'Training starten' })
    await waitFor(() => expect(control).toHaveAttribute('aria-disabled', 'false'))
    control.focus()
    fireEvent.click(control)
    fireEvent.click(control)
    expect(control).toHaveAttribute('aria-disabled', 'true')
    await act(async () => answer?.(runningSession))
    // The button means Pause now; the late click of a double click must not pause the ride.
    expect(screen.getByRole('button', { name: 'Pause' })).toBe(control)
    fireEvent.click(control)
    expect(trainingAction).toHaveBeenCalledTimes(1)
    expect(control).toHaveFocus()
    await waitFor(() => expect(control).toHaveAttribute('aria-disabled', 'false'))
    fireEvent.click(control)
    expect(vi.mocked(trainingAction).mock.calls.map(c => c[1])).toEqual(['start', 'pause'])
  })
  it('keeps showing the real state when an action fails (#258)', async () => {
    vi.mocked(trainingAction).mockRejectedValue(new Error('Pause nicht möglich.'))
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(await screen.findByText('Pause nicht möglich.')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Pause' })).toHaveAttribute('data-action', 'pause')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Pause' })).toHaveAttribute('aria-disabled', 'false'))
  })
  it('says so when nothing keeps the screen awake, and only then (#261)', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...runningSession, keep_awake: 'failed' })
    const { unmount } = render(<Panel />)
    expect(await screen.findByText(/Bildschirm kann während der Fahrt ausgehen/)).toBeVisible()
    unmount()
    vi.mocked(currentSession).mockResolvedValue({ ...runningSession, keep_awake: 'active' })
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    expect(screen.queryByText(/Bildschirm kann während der Fahrt ausgehen/)).not.toBeInTheDocument()
  })
  it('opens an independent settings window, closes on Escape and returns focus without changing training', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    const opener = screen.getByRole('button', { name: 'Einstellungen' }); opener.focus(); fireEvent.click(opener)
    const dialog = screen.getByRole('dialog', { name: 'Einstellungen' })
    expect(await within(dialog).findByLabelText(/Fahrergewicht/)).toBeVisible()
    for (const removed of ['Lastmodus dieser Einheit', 'Startgang', /Rollwiderstand/, /Steigungsfaktor/]) {
      expect(within(dialog).queryByLabelText(removed)).not.toBeInTheDocument()
    }
    expect(within(dialog).getByLabelText(/Fahrradgewicht/)).toBeVisible()
    expect(within(dialog).queryByRole('region', { name: 'Technische Trainingsanzeigen' })).not.toBeInTheDocument()
    fireEvent(dialog, new Event('cancel', { cancelable: true }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(opener).toHaveFocus()
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('allows pause while the explicit save checkpoint is waiting for disk acknowledgement', async () => {
    let resolve: (() => void) | undefined
    vi.mocked(saveTraining).mockImplementation(() => new Promise(r => { resolve = r }))
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }))
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    await screen.findByText('Pausiert', { exact: true })
    await act(async () => resolve?.())
    expect(await screen.findByText('Aktueller Trainingsstand wurde lokal gespeichert.')).toBeVisible()
    expect(saveTraining).toHaveBeenCalledTimes(1)
  })
  it('only exits after confirmation and explains the separate development server', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(within(screen.getByRole('navigation')).getByRole('button', { name: 'Beenden' }))
    expect(exitApplication).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }))
    expect(exitApplication).not.toHaveBeenCalled()
    fireEvent.click(within(screen.getByRole('navigation')).getByRole('button', { name: 'Beenden' }))
    fireEvent.click(screen.getByRole('button', { name: 'Anwendung beenden' }))
    expect(await screen.findByText('Anwendung beendet')).toBeVisible()
    expect(screen.getByText(/Entwicklungsserver läuft noch/)).toBeVisible()
    expect(exitApplication).toHaveBeenCalledWith(recordedSession.id, expect.any(AbortSignal))
  })
  it('reports an exit failure and keeps the confirmation open', async () => {
    vi.mocked(exitApplication).mockRejectedValue(new Error('Stop wurde nicht bestätigt.'))
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(within(screen.getByRole('navigation')).getByRole('button', { name: 'Beenden' }))
    fireEvent.click(screen.getByRole('button', { name: 'Anwendung beenden' }))
    expect(await within(screen.getByRole('dialog')).findByRole('alert')).toHaveTextContent('Stop wurde nicht bestätigt')
    expect(screen.queryByText('Anwendung beendet')).not.toBeInTheDocument()
  })
  it('aborts a pending save when the workspace unmounts', async () => {
    vi.mocked(saveTraining).mockImplementation(() => new Promise(() => {}))
    const view = render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }))
    await waitFor(() => expect(saveTraining).toHaveBeenCalledTimes(1))
    const signal = vi.mocked(saveTraining).mock.calls[0][1]
    view.unmount(); expect(signal.aborted).toBe(true)
  })
})
