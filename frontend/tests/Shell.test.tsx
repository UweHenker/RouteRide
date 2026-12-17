import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, trainingAction, trainingProfile } from '../src/api/sessions'
import { saveTraining, exitApplication } from '../src/api/application'
import { AccessContext } from '../src/features/accessContext'
import { pausedSession, readySession, recordedSession, runningSession } from './trainingFixture'
import { profile } from './profileFixture'
vi.mock('../src/api/sessions', () => ({ currentSession: vi.fn(), trainingProfile: vi.fn(), trainingAction: vi.fn(),
  prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingGear: vi.fn(), configureGearbox: vi.fn(), configureLoadMode: vi.fn() }))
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
  it('shows the requested twelve metrics and signed comparison, keeping settings out of the main view', async () => {
    const { container } = render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    expect([...container.querySelectorAll('.main-metrics dt')].map(n => n.textContent)).toEqual([
      'Gefahrene Distanz', 'Restdistanz', 'Trainingszeit', 'Geschwindigkeit', 'Steigung', 'Höhe',
      'Gefahrene Distanz der Originalfahrt', 'Abstand zur Originalfahrt', 'Trittfrequenz', 'Leistung', 'Herzfrequenz', 'Originalleistung (geschätzt)',
    ])
    expect(screen.getByText('−0,03 km')).toBeInTheDocument()
    expect(screen.getByText('Rückstand')).toBeInTheDocument()
    expect(screen.queryByLabelText(/Fahrergewicht/)).not.toBeInTheDocument()
    expect(within(screen.getByRole('navigation', { name: 'Hauptmenü' })).getAllByRole('button').map(n => n.textContent))
      .toEqual(['Strecke importieren', 'Trainingshistorie', 'Einstellungen', 'Werkzeuge', 'Beenden'])
  })
  it('keeps history and test tools in their own dialogs', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Einstellungen' }))
    const settings = screen.getByRole('dialog', { name: 'Einstellungen' })
    expect(within(settings).queryByText(/Trainingshistorie|Trainerdiagnose|Testwerkzeuge/)).not.toBeInTheDocument()
    fireEvent.click(within(settings).getByRole('button', { name: 'Einstellungen schließen' }))

    fireEvent.click(screen.getByRole('button', { name: 'Trainingshistorie' }))
    const history = screen.getByRole('dialog', { name: 'Trainingshistorie' })
    expect(await within(history).findByText('Noch keine Trainingseinheiten aufgezeichnet.')).toBeVisible()
    fireEvent.click(within(history).getByRole('button', { name: 'Trainingshistorie schließen' }))

    fireEvent.click(screen.getByRole('button', { name: 'Werkzeuge' }))
    const tools = screen.getByRole('dialog', { name: 'Werkzeuge' })
    for (const name of ['Trainer prüfen', 'Trainerdiagnose und Bericht', 'Mock-Trainer',
      'Fahrphysik ausprobieren', 'Testwerkzeuge ohne Hardware']) {
      expect(within(tools).getByRole('button', { name })).toBeVisible()
    }
    expect(within(tools).queryByRole('button', { name: 'Trainer-Ersttest' })).not.toBeInTheDocument()
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('uses one play icon for both start and resume, beside pause, stop and save', async () => {
    vi.mocked(currentSession).mockResolvedValue(readySession)
    vi.mocked(trainingAction).mockResolvedValueOnce(runningSession).mockResolvedValueOnce(pausedSession).mockResolvedValueOnce(runningSession)
    const { container } = render(<Panel />)
    const play = await screen.findByRole('button', { name: 'Training starten' })
    await waitFor(() => expect(play).toBeEnabled())
    expect(container.querySelectorAll('.training-actions button')).toHaveLength(4)
    expect(container.querySelectorAll('.training-actions .media-icon')).toHaveLength(4)
    expect(play.textContent).toBe('')
    fireEvent.click(play)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    await screen.findByText('Pausiert', { exact: true })
    expect(screen.getByRole('button', { name: 'Fortsetzen' })).toBe(play)
    fireEvent.click(play)
    await screen.findByText('Training läuft', { exact: true })
    expect(vi.mocked(trainingAction).mock.calls.map(c => c[1])).toEqual(['start', 'pause', 'resume'])
  })
  it('opens an independent settings window, closes on Escape and returns focus without changing training', async () => {
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    const opener = screen.getByRole('button', { name: 'Einstellungen' }); opener.focus(); fireEvent.click(opener)
    const dialog = screen.getByRole('dialog', { name: 'Einstellungen' })
    expect(await within(dialog).findByLabelText(/Fahrergewicht/)).toBeVisible()
    expect(within(dialog).getByLabelText('Lastmodus dieser Einheit')).toBeDisabled()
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
  it('lets a reader pause and stop, keeping editing and other training writes disabled', async () => {
    render(<AccessContext.Provider value={{ canControl: false }}><Panel /></AccessContext.Provider>)
    await screen.findByText('Training läuft', { exact: true })
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Training beenden' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Speichern' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Einstellungen' }))
    expect(await screen.findByLabelText(/Fahrergewicht/)).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Einstellungen speichern' })).toBeDisabled()
  })
  it.each(['ble', 'ble_test', 'ble_simulation', 'ble_gear', 'mock'] as const)(
    'limits the simulated disconnect for trainer source %s', async trainer_type => {
      vi.mocked(currentSession).mockResolvedValue({ ...runningSession, trainer_type })
      render(<Panel />)
      await screen.findByText('Training läuft', { exact: true })
      fireEvent.click(screen.getByRole('button', { name: 'Werkzeuge' }))
      fireEvent.click(screen.getByRole('button', { name: 'Testwerkzeuge ohne Hardware' }))
      const fault = screen.getByRole('button', { name: 'Trainingsverbindung unterbrechen' })
      if (trainer_type === 'mock') expect(fault).toBeEnabled()
      else expect(fault).toBeDisabled()
    },
  )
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
