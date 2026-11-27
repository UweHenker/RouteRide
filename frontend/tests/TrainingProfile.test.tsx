import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingProfile from '../src/components/TrainingProfile'
import { trainingProfile } from '../src/api/sessions'
import { profile } from './profileFixture'
import { runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({ trainingProfile: vi.fn() }))
beforeEach(() => { vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile) })

describe('session elevation profile', () => {
  it('loads once per session and moves the exact server position without changing the path', async () => {
    const { container, rerender } = render(<TrainingProfile session={runningSession} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    const path = container.querySelector('.profile-line')?.getAttribute('d')
    const before = container.querySelector('.live-profile-marker')?.getAttribute('cx')
    rerender(<TrainingProfile session={{ ...runningSession, distance_m: 50 }} stale={false} />)
    expect(container.querySelector('.live-profile-marker')?.getAttribute('cx')).not.toBe(before)
    expect(container.querySelector('.profile-line')?.getAttribute('d')).toBe(path)
    expect(trainingProfile).toHaveBeenCalledTimes(1)
    rerender(<TrainingProfile session={runningSession} stale />)
    expect(container.querySelector('.live-profile-marker')).toBeNull()
  })
  it('reports a failed profile and supports explicit retry', async () => {
    vi.mocked(trainingProfile).mockRejectedValueOnce(new Error('offline'))
    render(<TrainingProfile session={runningSession} stale={false} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Trainingsprofil konnte nicht geladen')
    fireEvent.click(screen.getByRole('button', { name: 'Profil erneut laden' }))
    expect(await screen.findByRole('img', { name: /Live-Höhenprofil/ })).toBeInTheDocument()
  })
  it('aborts a previous profile when the session changes and never renders its late result', async () => {
    let resolveOld: ((value: typeof profile) => void) | undefined
    vi.mocked(trainingProfile).mockImplementationOnce(() => new Promise(resolve => { resolveOld = resolve }))
    const { rerender } = render(<TrainingProfile session={runningSession} stale={false} />)
    const signal = vi.mocked(trainingProfile).mock.calls[0][1]
    rerender(<TrainingProfile session={{ ...runningSession, id: 'new-session' }} stale={false} />)
    expect(signal.aborted).toBe(true)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    await act(async () => { resolveOld?.({ ...profile, distance_m: 999 }) })
    expect(screen.queryByText('1,00 km')).not.toBeInTheDocument()
    expect(screen.getByText('0,10 km')).toBeInTheDocument()
  })
})
