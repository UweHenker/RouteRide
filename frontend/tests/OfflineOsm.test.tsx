import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { loadPlaces, loadSignposts } from '../src/api/places'
import { trainingProfile } from '../src/api/sessions'
import TrainingProfile from '../src/components/TrainingProfile'
import { retryDelayMs, RETRY_DELAYS_MS } from '../src/features/usePlaceSigns'
import { profile } from './profileFixture'
import { runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({ trainingProfile: vi.fn() }))

const flush = () => act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve() })

describe('offline OpenStreetMap data and automatic retry (#225, ADR 0056)', () => {
  beforeEach(() => {
    vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile)
    vi.mocked(loadPlaces).mockReset().mockResolvedValue({ places: [], country: 'DE' })
    vi.mocked(loadSignposts).mockReset().mockResolvedValue([])
  })
  afterEach(() => { vi.useRealTimers() })

  it('accepts only a well-formed offline marker', async () => {
    const { offlineSource } = await vi.importActual<typeof import('../src/api/places')>('../src/api/places')
    expect(offlineSource({ routeride_source: { kind: 'offline', date: '2026-12-22', license: '© OpenStreetMap contributors, ODbL 1.0' } }))
      .toEqual({ date: '2026-12-22', license: '© OpenStreetMap contributors, ODbL 1.0' })
    for (const bad of [{}, { routeride_source: null }, { routeride_source: { kind: 'online', date: '2026-12-22', license: 'x' } },
      { routeride_source: { kind: 'offline', date: '22.12.2026', license: 'x' } }, null, 'offline'])
      expect(offlineSource(bad)).toBeNull()
  })

  it('waits longer after each failure, at most five minutes', () => {
    expect([1, 2, 3, 4, 9].map(retryDelayMs)).toEqual([30_000, 60_000, 120_000, 300_000, 300_000])
    expect(RETRY_DELAYS_MS.at(-1)).toBe(300_000)
  })

  it('says that installed data are used and nothing is sent', async () => {
    vi.mocked(loadPlaces).mockResolvedValue({ places: [], country: 'DE',
      offline: { date: '2026-12-22', license: '© OpenStreetMap contributors, ODbL 1.0' } })
    render(<TrainingProfile session={runningSession} stale={false} />)
    const hint = await screen.findByText(/mit RouteRide installiert/)
    expect(hint).toHaveTextContent('Datenstand 22.12.2026')
    expect(hint).toHaveTextContent('© OpenStreetMap-Mitwirkende, ODbL')
    expect(hint).toHaveTextContent('Es wird nichts übertragen.')
    expect(hint).not.toHaveTextContent('IP-Adresse')
  })

  it('asks the servers again by itself after a failure, without touching the ride', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    vi.mocked(loadSignposts).mockRejectedValueOnce(new Error('Kartendienst nicht erreichbar (overpass-api.de: HTTP 502)'))
      .mockRejectedValueOnce(new Error('Kartendienst nicht erreichbar (overpass-api.de: HTTP 502)'))
      .mockResolvedValue([])
    render(<TrainingProfile session={runningSession} stale={false} />)
    await flush()
    expect(loadSignposts).toHaveBeenCalledTimes(1)
    expect(screen.getByText(/Wegweiser nicht verfügbar/)).toHaveTextContent('Neuer Versuch automatisch in 30 s.')
    await act(async () => { vi.advanceTimersByTime(29_000) })
    expect(loadSignposts).toHaveBeenCalledTimes(1)
    await act(async () => { vi.advanceTimersByTime(1_000) })
    await flush()
    expect(loadSignposts).toHaveBeenCalledTimes(2)
    expect(screen.getByText(/Wegweiser nicht verfügbar/)).toHaveTextContent('Neuer Versuch automatisch in 60 s.')
    await act(async () => { vi.advanceTimersByTime(60_000) })
    await flush()
    expect(loadSignposts).toHaveBeenCalledTimes(3)
    expect(screen.queryByText(/Wegweiser nicht verfügbar/)).toBeNull()
    // Loaded: no further requests.
    await act(async () => { vi.advanceTimersByTime(600_000) })
    expect(loadSignposts).toHaveBeenCalledTimes(3)
  })

  it('stops retrying when the ride view goes away', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    vi.mocked(loadPlaces).mockRejectedValue(new Error('Ortsdienst nicht erreichbar'))
    const { unmount } = render(<TrainingProfile session={runningSession} stale={false} />)
    await flush()
    expect(loadPlaces).toHaveBeenCalledTimes(1)
    unmount()
    await act(async () => { vi.advanceTimersByTime(600_000) })
    expect(loadPlaces).toHaveBeenCalledTimes(1)
  })
})
