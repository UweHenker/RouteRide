import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel, { type TrainingCandidate } from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, prepareSimulation, prepareTraining, setSimulationSpeed, trainingAction, trainingProfile,
  validSession, type TrainingSession } from '../src/api/sessions'
import { subscribeLive } from '../src/api/live'
import { profile } from './profileFixture'
import { readySession, runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', async () => ({
  ...await vi.importActual<typeof import('../src/api/sessions')>('../src/api/sessions'),
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(), prepareSimulation: vi.fn(), setSimulationSpeed: vi.fn(),
}))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))

const candidate = { file: new File(['<gpx/>'], 'test.gpx'), profile }
const simReady: TrainingSession = { ...readySession, simulation_speed: 5, recording_status: 'disabled' }
const simRunning: TrainingSession = { ...runningSession, simulation_speed: 5, recording_status: 'disabled' }
function Panel({ candidate }: { candidate: TrainingCandidate | null }) {
  const feed = useLiveSession()
  return <TrainingPanel candidate={candidate} feed={feed} />
}
const box = () => screen.getByRole('checkbox', { name: 'Simulation ohne Trainer' })

beforeEach(() => {
  vi.mocked(subscribeLive).mockClear()
  vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile)
  vi.mocked(currentSession).mockReset().mockResolvedValue(null)
  vi.mocked(prepareTraining).mockReset()
  vi.mocked(prepareSimulation).mockReset().mockResolvedValue(simReady)
  vi.mocked(setSimulationSpeed).mockReset().mockResolvedValue({ ...simRunning, simulation_speed: 10 })
  vi.mocked(trainingAction).mockReset().mockResolvedValue(simRunning)
})

describe('simulation without trainer (#216)', () => {
  it('starts the loaded route as a simulation in time lapse instead of preparing a trainer', async () => {
    render(<Panel candidate={candidate} />)
    await waitFor(() => expect(currentSession).toHaveBeenCalled())
    expect(screen.queryByRole('combobox', { name: 'Zeitraffer' })).not.toBeInTheDocument()
    fireEvent.click(box())
    expect(screen.getByRole('combobox', { name: 'Zeitraffer' })).toHaveValue('5')
    fireEvent.change(screen.getByRole('combobox', { name: 'Zeitraffer' }), { target: { value: '2' } })
    expect(setSimulationSpeed).not.toHaveBeenCalled() // nothing is running yet
    const start = screen.getByRole('button', { name: 'Simulation starten' })
    await waitFor(() => expect(start).toBeEnabled())
    fireEvent.click(start)
    await waitFor(() => expect(trainingAction).toHaveBeenCalledWith('training-1', 'start', expect.any(AbortSignal)))
    expect(prepareSimulation).toHaveBeenCalledWith({ file: candidate.file }, 0, 0, 2, expect.any(AbortSignal))
    expect(prepareTraining).not.toHaveBeenCalled()
    expect(trainingAction).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Training läuft', { exact: true })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Trainerverbindung' })).toHaveTextContent('Simulation ohne Trainer · 5×')
    expect(screen.getByText(/Simulation ohne Trainer · 5× · keine Aufzeichnung/)).toBeInTheDocument()
    expect(box()).toBeChecked()
    expect(box()).toBeDisabled()
    // Values of the virtual rider are marked as simulated, not as measured; nothing is recorded.
    const source = (label: string) => [...document.querySelectorAll('.main-metrics dt')].find(dt => dt.textContent === label)!
    expect(source('Leistung')).toHaveAttribute('data-source', 'simuliert')
    expect(source('Trittfrequenz')).toHaveAttribute('data-source', 'simuliert')
    expect(screen.getByText('Keine Aufzeichnung')).toBeInTheDocument()
  })
  it('changes the speed of a running simulation', async () => {
    vi.mocked(currentSession).mockResolvedValue(simRunning)
    render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    const speed = screen.getByRole('combobox', { name: 'Zeitraffer' })
    expect(speed).toHaveValue('5')
    fireEvent.change(speed, { target: { value: '10' } })
    await waitFor(() => expect(setSimulationSpeed).toHaveBeenCalledWith('training-1', 10, expect.any(AbortSignal)))
    await waitFor(() => expect(speed).toHaveValue('10'))
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('shows a refused speed change', async () => {
    vi.mocked(currentSession).mockResolvedValue(simRunning)
    vi.mocked(setSimulationSpeed).mockRejectedValue(new Error('Die Geschwindigkeit gibt es nur bei einer laufenden Simulation.'))
    render(<Panel candidate={null} />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.change(screen.getByRole('combobox', { name: 'Zeitraffer' }), { target: { value: '1' } })
    expect(await screen.findByText('Die Geschwindigkeit gibt es nur bei einer laufenden Simulation.')).toBeInTheDocument()
  })
  it('needs a loaded route', async () => {
    render(<Panel candidate={null} />)
    await waitFor(() => expect(currentSession).toHaveBeenCalled())
    fireEvent.click(box())
    expect(screen.getByRole('button', { name: 'Simulation starten' })).toBeDisabled()
    expect(prepareSimulation).not.toHaveBeenCalled()
  })
  it('is not offered while a real ride is prepared and never ends it', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...readySession, trainer_type: 'ble' })
    render(<Panel candidate={candidate} />)
    await screen.findByText('Bereit', { exact: true })
    expect(box()).toBeDisabled()
    expect(box()).not.toBeChecked()
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeInTheDocument()
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('does not start when the simulation cannot be prepared', async () => {
    vi.mocked(prepareSimulation).mockRejectedValue(new Error('Bitte das laufende Training zuerst beenden.'))
    render(<Panel candidate={candidate} />)
    await waitFor(() => expect(currentSession).toHaveBeenCalled())
    fireEvent.click(box())
    const start = screen.getByRole('button', { name: 'Simulation starten' })
    await waitFor(() => expect(start).toBeEnabled())
    await act(async () => { fireEvent.click(start) })
    expect(await screen.findByText('Bitte das laufende Training zuerst beenden.')).toBeInTheDocument()
    expect(trainingAction).not.toHaveBeenCalled()
  })
  it('accepts simulation speeds only for MockTrainer rides', async () => {
    const actual = await vi.importActual<typeof import('../src/api/sessions')>('../src/api/sessions')
    expect(actual.validSession(simReady)).toBe(true)
    expect(actual.validSession({ ...simReady, simulation_speed: null })).toBe(true)
    expect(actual.validSession({ ...simReady, simulation_speed: 3 })).toBe(false)
    expect(actual.validSession({ ...simReady, trainer_type: 'ble_gear' })).toBe(false)
    expect(validSession).toBe(actual.validSession)
  })
})
