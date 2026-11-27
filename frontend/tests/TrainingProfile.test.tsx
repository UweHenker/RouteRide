import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingProfile from '../src/components/TrainingProfile'
import { trainingProfile } from '../src/api/sessions'
import { profile } from './profileFixture'
import { runningSession, recordedSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({ trainingProfile: vi.fn() }))
beforeEach(() => { vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile) })
afterEach(() => { vi.restoreAllMocks() })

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
  it('moves both map/profile markers from one snapshot without rebuilding the map or losing tile consent', async () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
    const { container, rerender } = render(<TrainingProfile session={recordedSession} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    const map = container.querySelector('.leaflet-container')
    const gold = container.querySelector('.route-map-live')?.getAttribute('d')
    const blue = container.querySelector('.route-map-original')?.getAttribute('d')
    const profileBlue = container.querySelector('.original-profile-marker')?.getAttribute('cx')
    fireEvent.click(screen.getByRole('button', { name: 'OpenStreetMap laden' }))
    const next = { ...recordedSession, distance_m: 50, latitude_deg: 52.5205,
      original: { ...recordedSession.original, distance_m: 80, latitude_deg: 52.5208 } }
    rerender(<TrainingProfile session={next} stale={false} />)
    expect(container.querySelector('.leaflet-container')).toBe(map)
    expect(container.querySelector('.route-map-live')?.getAttribute('d')).not.toBe(gold)
    expect(container.querySelector('.route-map-original')?.getAttribute('d')).not.toBe(blue)
    expect(container.querySelector('.original-profile-marker')?.getAttribute('cx')).not.toBe(profileBlue)
    expect(screen.getByRole('button', { name: 'Online-Karte ausblenden' })).toBeInTheDocument()
    expect(trainingProfile).toHaveBeenCalledTimes(1)
    rerender(<TrainingProfile session={next} stale />)
    expect(container.querySelector('.route-map-live')).toHaveAttribute('stroke-opacity', '0')
    expect(container.querySelector('.route-map-original')).toHaveAttribute('fill-opacity', '0')
    expect(container.querySelector('.original-profile-marker')).toBeNull()
  })
  it('explains missing or unusable recorded times and shows no blue marker', async () => {
    const { container, rerender } = render(<TrainingProfile session={runningSession} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    expect(screen.getByText(/GPX-Zeitstempel fehlen/)).toBeInTheDocument()
    expect(container.querySelector('.original-profile-marker')).toBeNull()
    rerender(<TrainingProfile session={{ ...runningSession,
      original: { ...runningSession.original, status: 'invalid_time' } }} stale={false} />)
    expect(screen.getByText(/nicht streng aufsteigend/)).toBeInTheDocument()
  })
})
