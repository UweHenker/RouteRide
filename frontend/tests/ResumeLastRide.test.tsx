import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingWorkspace from '../src/components/TrainingWorkspace'
import { currentSession, prepareSavedTraining, prepareTraining, trainingProfile } from '../src/api/sessions'
import { lastRideResume, validResume, type ResumePoint } from '../src/api/history'
import { loadRoute } from '../src/api/library'
import { subscribeLive } from '../src/api/live'
import { profile } from './profileFixture'
import { readySession, runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(),
}))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))
vi.mock('../src/api/history', async importOriginal => ({
  ...await importOriginal<typeof import('../src/api/history')>(), lastRideResume: vi.fn(),
}))
vi.mock('../src/api/library', async importOriginal => ({
  ...await importOriginal<typeof import('../src/api/library')>(), loadRoute: vi.fn(), listRoutes: vi.fn(),
}))

const routeId = '66666666-1111-4444-8888-111111111111'
const point: ResumePoint = {
  history_id: '77777777-1111-4444-8888-111111111111', route_id: routeId, route_name: 'Hausrunde',
  track_index: 0, segment_index: 0, position_m: 40, route_length_m: 100, remaining_m: 60,
}
const route = { id: routeId, name: 'Hausrunde', track_count: 1, segment_count: 1, point_count: 2,
  distance_m: 100, ascent_m: 10, ascent_complete: true, created_at: '2026-12-19T10:00:00+00:00', byte_size: 10 }

beforeEach(() => {
  vi.mocked(subscribeLive).mockClear()
  vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile)
  vi.mocked(currentSession).mockReset().mockResolvedValue(null)
  vi.mocked(prepareTraining).mockReset()
  vi.mocked(prepareSavedTraining).mockReset().mockResolvedValue({ ...readySession, route_id: routeId, start_offset_m: 40 })
  vi.mocked(lastRideResume).mockReset().mockResolvedValue(point)
  vi.mocked(loadRoute).mockReset().mockResolvedValue({ route, profile, warnings: [] })
})

describe('continue the last ride (ADR 0048)', () => {
  it('loads the route of the last ride and prepares it from its end position', async () => {
    render(<TrainingWorkspace />)
    const button = await screen.findByRole('button', { name: 'Letzte Fahrt fortsetzen' })
    expect(button).toHaveAttribute('title', 'Hausrunde ab km 0,0 weiterfahren')
    await waitFor(() => expect(button).toBeEnabled())
    expect(prepareSavedTraining).not.toHaveBeenCalled()
    fireEvent.click(button)
    expect(await screen.findByText(/Fortsetzung der letzten Fahrt ab km 0,0 · noch 0,1 km/)).toBeInTheDocument()
    expect(screen.getByText(/Distanz, Zeit und Durchschnitte beginnen bei null/)).toBeInTheDocument()
    expect(loadRoute).toHaveBeenCalledWith(routeId, expect.any(AbortSignal))
    // Preparing stays an explicit action; nothing starts by itself.
    expect(prepareSavedTraining).not.toHaveBeenCalled()
    const prepare = screen.getByRole('button', { name: 'Mock-Training vorbereiten' })
    await waitFor(() => expect(prepare).toBeEnabled())
    fireEvent.click(prepare)
    await waitFor(() => expect(prepareSavedTraining).toHaveBeenCalledWith(
      routeId, 0, 0, expect.any(AbortSignal), undefined, 40))
  })

  it('offers nothing when the last ride cannot be continued', async () => {
    vi.mocked(lastRideResume).mockResolvedValue(null)
    render(<TrainingWorkspace />)
    await waitFor(() => expect(lastRideResume).toHaveBeenCalled())
    expect(screen.queryByRole('button', { name: 'Letzte Fahrt fortsetzen' })).not.toBeInTheDocument()
  })

  it('is not offered during an active ride', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    render(<TrainingWorkspace />)
    await screen.findByText('Training läuft')
    await act(async () => { await Promise.resolve() })
    expect(lastRideResume).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: 'Letzte Fahrt fortsetzen' })).not.toBeInTheDocument()
  })

  it('shows why a deleted route cannot be continued', async () => {
    vi.mocked(loadRoute).mockRejectedValue(new Error('Strecke nicht gefunden.'))
    render(<TrainingWorkspace />)
    const button = await screen.findByRole('button', { name: 'Letzte Fahrt fortsetzen' })
    await waitFor(() => expect(button).toBeEnabled())
    fireEvent.click(button)
    expect(await screen.findByRole('alert')).toHaveTextContent('Strecke nicht gefunden.')
  })

  it('validates the resume answer', () => {
    expect(validResume(point)).toBe(true)
    expect(validResume({ ...point, remaining_m: 10 })).toBe(false)
    expect(validResume({ ...point, position_m: 100, remaining_m: 0 })).toBe(false)
    expect(validResume({ ...point, route_id: 'x' })).toBe(false)
  })
})
