import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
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
  it('puts map and elevation profile on the left beside the controls (#203, supersedes #163)', async () => {
    const { container } = render(<TrainingProfile session={runningSession} stale={false}
      aside={<div className="ride-controls">Steuerung</div>} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    const layout = container.querySelector('.ride-layout')!
    expect(layout.querySelector('.route-map')).not.toBeNull()
    expect(layout.querySelector('.ride-controls')).toHaveTextContent('Steuerung')
    const elevation = container.querySelector('.ride-elevation')!
    expect(container.querySelector('.ride-route')!.contains(elevation)).toBe(true)
    expect(elevation.querySelector('.elevation-chart')).not.toBeNull()
  })
  it('keeps the controls mounted when a ride is prepared and ends', async () => {
    const aside = <button>Steuerung</button>
    const { rerender } = render(<TrainingProfile session={null} stale={false} aside={aside}
      fallback={<p>Strecke wählen</p>} />)
    const control = screen.getByRole('button', { name: 'Steuerung' })
    expect(screen.getByText('Strecke wählen')).toBeInTheDocument()
    expect(trainingProfile).not.toHaveBeenCalled()
    rerender(<TrainingProfile session={runningSession} stale={false} aside={aside} fallback={<p>Strecke wählen</p>} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    expect(screen.getByRole('button', { name: 'Steuerung' })).toBe(control)
    expect(screen.queryByText('Strecke wählen')).not.toBeInTheDocument()
    rerender(<TrainingProfile session={null} stale={false} aside={aside} fallback={<p>Strecke wählen</p>} />)
    expect(screen.getByRole('button', { name: 'Steuerung' })).toBe(control)
    expect(document.querySelector('.ride-elevation')).toBeNull()
  })
  it('keeps the controls visible while the profile loads or fails', async () => {
    vi.mocked(trainingProfile).mockRejectedValueOnce(new Error('offline'))
    render(<TrainingProfile session={runningSession} stale={false} aside={<p>Steuerung</p>} />)
    expect(screen.getByText('Steuerung')).toBeInTheDocument()
    expect(await screen.findByRole('alert')).toHaveTextContent('Trainingsprofil konnte nicht geladen')
    expect(screen.getByText('Steuerung')).toBeInTheDocument()
  })
  it('widens the chart instead of enlarging text when the profile is wide (#163)', async () => {
    let callback: ResizeObserverCallback | undefined
    vi.stubGlobal('ResizeObserver', class { constructor(cb: ResizeObserverCallback) { callback = cb } observe() {} disconnect() {} })
    const { container } = render(<TrainingProfile session={runningSession} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    const chart = container.querySelector('.elevation-chart svg')!
    await waitFor(() => expect(callback).toBeDefined()) // the observer starts in an effect after the first paint
    act(() => callback?.([{ target: chart, contentRect: { width: 1800, height: 200 } } as unknown as ResizeObserverEntry], {} as ResizeObserver))
    expect(chart.getAttribute('viewBox')).toBe('0 0 1800 200')
    expect(container.querySelector('.profile-axis')?.getAttribute('d')).toContain('H1755')
    vi.unstubAllGlobals()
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
  it('moves both map/profile markers from one snapshot without rebuilding the map or losing automatic tiles', async () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
    const { container, rerender } = render(<TrainingProfile session={recordedSession} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    // Leaflet sets up the map in an effect; on a busy CI runner that can follow the profile (#223).
    const map = await waitFor(() => {
      const found = container.querySelector('.leaflet-container')
      expect(found).not.toBeNull()
      return found
    })
    const gold = container.querySelector('.route-map-live')?.getAttribute('d')
    const blue = container.querySelector('.route-map-original')?.getAttribute('style')
    const profileBlue = container.querySelector('.original-profile-marker')?.getAttribute('x')
    const next = { ...recordedSession, distance_m: 50, latitude_deg: 52.5205,
      original: { ...recordedSession.original, distance_m: 80, latitude_deg: 52.5208 } }
    rerender(<TrainingProfile session={next} stale={false} />)
    expect(container.querySelector('.leaflet-container')).toBe(map)
    expect(container.querySelector('.route-map-live')?.getAttribute('d')).not.toBe(gold)
    expect(container.querySelector('.route-map-original')?.getAttribute('style')).not.toBe(blue)
    expect(container.querySelector('.original-profile-marker')?.getAttribute('x')).not.toBe(profileBlue)
    expect(container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(0)
    expect(trainingProfile).toHaveBeenCalledTimes(1)
    rerender(<TrainingProfile session={next} stale />)
    expect(container.querySelector('.route-map-live')).toHaveAttribute('stroke-opacity', '0')
    expect(container.querySelector('.route-map-original')).toHaveStyle({ opacity: '0' })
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
  it('changes race colors without rebuilding the map, losing tiles or confusing pause speed with progress', async () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
    const { container, rerender } = render(<TrainingProfile session={recordedSession} stale={false} />)
    await screen.findByRole('img', { name: /Live-Höhenprofil/ })
    await waitFor(() => expect(container.querySelector('.route-map-live')).toHaveAttribute('fill', '#dc2626'))
    const map = container.querySelector('.leaflet-container')
    const marker = container.querySelector('.route-map-live')!
    const profileMarker = () => container.querySelector('.live-profile-marker')!
    expect(marker).toHaveAttribute('fill', '#dc2626')
    expect(profileMarker()).toHaveStyle({ fill: '#dc2626' })
    const ahead = { ...recordedSession, state: 'paused' as const, speed_mps: 0, distance_m: 60 }
    rerender(<TrainingProfile session={ahead} stale={false} />)
    expect(container.querySelector('.leaflet-container')).toBe(map)
    expect(container.querySelector('.route-map-live')).toBe(marker)
    expect(marker).toHaveAttribute('fill', '#16a34a')
    expect(marker).toHaveAttribute('aria-label', 'Training: Vorsprung')
    expect(profileMarker()).toHaveStyle({ fill: '#16a34a' })
    expect(container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(0)
    rerender(<TrainingProfile session={{ ...ahead, distance_m: 40 }} stale={false} />)
    expect(marker).toHaveAttribute('fill', '#64748b')
    expect(marker).toHaveAttribute('aria-label', 'Training: Gleichauf')
    rerender(<TrainingProfile session={runningSession} stale={false} />)
    expect(marker).toHaveAttribute('fill', '#64748b')
    expect(marker).toHaveAttribute('aria-label', 'Training: Vergleich nicht verfügbar')
    rerender(<TrainingProfile session={ahead} stale />)
    expect(marker).toHaveAttribute('fill', '#64748b')
    expect(marker).toHaveAttribute('fill-opacity', '0')
    expect(profileMarker()).toBeNull()
  })
})
