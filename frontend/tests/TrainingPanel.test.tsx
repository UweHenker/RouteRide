import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel from '../src/components/TrainingPanel'
import { currentSession, prepareTraining, trainingAction, type TrainingSession } from '../src/api/sessions'
import { profile } from './profileFixture'
import { pausedSession, readySession, runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), trainingAction: vi.fn(),
}))
const candidate = { file: new File(['<gpx/>'], 'test.gpx'), profile }

beforeEach(() => {
  vi.mocked(currentSession).mockReset().mockResolvedValue(null)
  vi.mocked(prepareTraining).mockReset().mockResolvedValue(readySession)
  vi.mocked(trainingAction).mockReset().mockResolvedValue(runningSession)
})

async function prepare() {
  const button = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
  await waitFor(() => expect(button).toBeEnabled())
  fireEvent.click(button)
  await screen.findByText('Bereit', { exact: true })
}

describe('training controls', () => {
  it('only prepares after a user action and passes explicit segment indices', async () => {
    render(<TrainingPanel candidate={candidate} />)
    expect(prepareTraining).not.toHaveBeenCalled()
    expect(trainingAction).not.toHaveBeenCalled()
    await prepare()
    expect(prepareTraining).toHaveBeenCalledWith(candidate.file, 0, 0, expect.any(AbortSignal))
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Mock-Training vorbereiten' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Training starten' }))
    expect(await screen.findByText('Training läuft', { exact: true })).toBeInTheDocument()
    expect(trainingAction).toHaveBeenCalledWith('training-1', 'start', expect.any(AbortSignal))
    expect(screen.getByText('10,0 m')).toBeInTheDocument()
    expect(screen.getByRole('progressbar')).toHaveAttribute('value', '10')
  })

  it('restores an active session without uploading its file again', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    vi.mocked(trainingAction).mockResolvedValue(pausedSession)
    render(<TrainingPanel candidate={null} />)
    expect(await screen.findByText('Training läuft', { exact: true })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(await screen.findByText('Pausiert', { exact: true })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Fortsetzen' })).toBeEnabled()
    expect(prepareTraining).not.toHaveBeenCalled()
  })

  it('waits for fresh power and never offers automatic recovery from fault', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...readySession, telemetry_ready: false, power_w: null })
    const { unmount } = render(<TrainingPanel candidate={candidate} />)
    await screen.findByText('Bereit', { exact: true })
    expect(screen.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    unmount()
    vi.mocked(currentSession).mockResolvedValue({ ...readySession, state: 'fault',
      reason: 'connection_lost', telemetry_ready: false, stop_confirmed: false })
    render(<TrainingPanel candidate={candidate} />)
    await screen.findByText('Fehler', { exact: true })
    expect(screen.getByRole('button', { name: 'Fortsetzen' })).toBeDisabled()
    expect(screen.getByText('Stop wurde nicht bestätigt.')).toBeInTheDocument()
    expect(trainingAction).not.toHaveBeenCalled()
  })

  it('rejects unusable segment previews and permits retry after preparation failure', async () => {
    const data = structuredClone(profile)
    data.segments[0].points[0].elevation_m = null
    const { unmount } = render(<TrainingPanel candidate={{ ...candidate, profile: data }} />)
    expect(screen.getByRole('button', { name: 'Mock-Training vorbereiten' })).toBeDisabled()
    unmount()
    vi.mocked(prepareTraining).mockRejectedValueOnce(new Error('Upload fehlgeschlagen.'))
    render(<TrainingPanel candidate={candidate} />)
    const button = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
    await waitFor(() => expect(button).toBeEnabled())
    fireEvent.click(button)
    expect(await screen.findByRole('alert')).toHaveTextContent('Upload fehlgeschlagen.')
    fireEvent.click(button)
    await screen.findByText('Bereit', { exact: true })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('does not let an older poll overwrite a completed pause command', async () => {
    vi.useFakeTimers()
    try {
      let resolvePoll: ((state: TrainingSession) => void) | undefined
      vi.mocked(currentSession).mockResolvedValueOnce(runningSession)
        .mockImplementationOnce(() => new Promise(resolve => { resolvePoll = resolve }))
      vi.mocked(trainingAction).mockResolvedValue(pausedSession)
      render(<TrainingPanel candidate={null} />)
      await act(async () => { await Promise.resolve() })
      await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
      fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
      await act(async () => { await Promise.resolve() })
      await act(async () => { resolvePoll?.(runningSession); await Promise.resolve() })
      expect(screen.getByText('Pausiert', { exact: true })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('aborts pending preparation and prevents duplicate requests on unmount', async () => {
    vi.mocked(prepareTraining).mockImplementation(() => new Promise(() => {}))
    const { unmount } = render(<TrainingPanel candidate={candidate} />)
    const button = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
    await waitFor(() => expect(button).toBeEnabled())
    fireEvent.click(button)
    expect(button).toBeDisabled()
    expect(prepareTraining).toHaveBeenCalledTimes(1)
    const signal = vi.mocked(prepareTraining).mock.calls[0][3]
    unmount()
    expect(signal.aborted).toBe(true)
  })
})
