import { describe, expect, it, vi } from 'vitest'
import { currentSession, prepareTraining, trainingAction, trainingProfile } from '../src/api/sessions'
import { profile } from './profileFixture'
import { readySession, recordedSession } from './trainingFixture'

const signal = () => new AbortController().signal
const response = (data: unknown, ok = true) => ({ ok, json: async () => data })
describe('training API contract', () => {
  it.each([
    { ...readySession.gear, number: 0 }, { ...readySession.gear, number: 25 },
    { ...readySession.gear, ratios: [1] }, { ...readySession.gear, ratio: 999 },
    { ...readySession.gear, ratios: Array(24).fill(1) }, { ...readySession.gear, revision: -1 },
    { ...readySession.gear, load_effective: true }, { ...readySession.gear, input_source: 'keyboard' },
    { ...readySession.gear, click_status: 'paired' },
    { ...readySession.gear, max_gear: 30 }, { ...readySession.gear, max_gear: 25 },
  ])('rejects malformed gear snapshots', async gear => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...readySession, gear })))
    await expect(currentSession(signal())).rejects.toThrow('Ungültiger Trainingszustand')
  })

  it('accepts the 30-gear bike with shared ratios and start gear 10 (ADR 0027)', async () => {
    const pairs = [[26, 36], [26, 32], [26, 28], [36, 36], [26, 24], [36, 32], [26, 21], [36, 28], [48, 36], [26, 19],
      [36, 24], [48, 32], [26, 17], [36, 21], [48, 28], [26, 15], [36, 19], [26, 13], [48, 24], [36, 17],
      [48, 21], [26, 11], [36, 15], [48, 19], [36, 13], [48, 17], [48, 15], [36, 11], [48, 13], [48, 11]]
    const ratios = pairs.map(([front, rear]) => front / rear)
    const gear = { ...readySession.gear, ratios, max_gear: 30 as const, number: 10, start_gear: 10, ratio: ratios[9] }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...readySession, gear })))
    expect((await currentSession(signal()))?.gear.max_gear).toBe(30)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...readySession, gear: { ...gear, number: 31 } })))
    await expect(currentSession(signal())).rejects.toThrow('Ungültiger Trainingszustand')
  })

  it('supports an empty manager and safely encodes actions and upload selection', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response(null)).mockResolvedValue(response(readySession))
    vi.stubGlobal('fetch', fetchMock)
    expect(await currentSession(signal())).toBeNull()
    const file = new File(['<gpx/>'], 'test.gpx')
    await prepareTraining(file, 1, 2, signal())
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions?track_index=1&segment_index=2',
      expect.objectContaining({ method: 'POST', body: file }))
    await trainingAction('id/path', 'pause', signal())
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions/id%2Fpath/actions',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ action: 'pause' }) }))
  })
  it.each([{}, { ...readySession, state: 'unknown' }, { ...readySession, distance_m: -1 },
    { ...readySession, distance_m: 101 }, { ...readySession, elapsed_s: Infinity },
    { ...readySession, trainer_type: 'real' }, { ...readySession, events: [null] },
    { ...readySession, sample_timeout_s: 0 }, { ...readySession, elevation_m: Infinity },
    { ...readySession, trainer_speed_mps: -1 },
    { ...readySession, latitude_deg: 91 }, { ...readySession, longitude_deg: 180 },
    { ...recordedSession, original: { ...recordedSession.original, duration_s: 0 } },
    { ...recordedSession, original: { ...recordedSession.original, distance_m: 101 } },
    { ...recordedSession, original: { ...recordedSession.original, latitude_deg: null } },
    { ...readySession, original: { ...readySession.original, distance_m: 0 } },
  ])('rejects malformed states', async data => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    await expect(currentSession(signal())).rejects.toThrow('Ungültiger Trainingszustand')
  })
  it('presents stable server error messages', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({
      detail: { code: 'invalid_transition', message: 'Aktion nicht möglich.' },
    }, false)))
    await expect(trainingAction('id', 'start', signal())).rejects.toThrow('Aktion nicht möglich.')
  })
  it('fetches and validates the profile of exactly one session segment', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response(profile))
      .mockResolvedValueOnce(response({ ...profile, segments: [] }))
    vi.stubGlobal('fetch', fetchMock)
    expect(await trainingProfile('id/path', signal())).toEqual(profile)
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions/id%2Fpath/profile', expect.any(Object))
    await expect(trainingProfile('id', signal())).rejects.toThrow('Ungültiges Trainingsprofil')
  })
})

describe('simulation API (#216)', () => {
  it('prepares a simulation from a file or a saved route and changes its speed', async () => {
    const { prepareSimulation, setSimulationSpeed } = await import('../src/api/sessions')
    const simulated = { ...readySession, simulation_speed: 5, recording_status: 'disabled' }
    const fetchMock = vi.fn().mockResolvedValue(response(simulated))
    vi.stubGlobal('fetch', fetchMock)
    const file = new File(['<gpx/>'], 'test.gpx')
    expect((await prepareSimulation({ file }, 0, 1, 5, signal())).simulation_speed).toBe(5)
    expect(fetchMock).toHaveBeenLastCalledWith('/api/v1/sessions?track_index=0&segment_index=1&simulation=true&simulation_speed=5',
      expect.objectContaining({ method: 'POST', body: file }))
    await prepareSimulation({ routeId: 'route-1', startOffsetM: 250 }, 0, 0, 5, signal())
    expect(JSON.parse(fetchMock.mock.lastCall![1].body)).toEqual({ route_id: 'route-1', track_index: 0, segment_index: 0,
      simulation: true, simulation_speed: 5, start_offset_m: 250 })
    // The server must confirm the requested simulation; a plain ride is refused.
    await expect(prepareSimulation({ file }, 0, 0, 10, signal())).rejects.toThrow('Ungültiger Simulationszustand')
    await setSimulationSpeed('a/b', 10, signal())
    expect(fetchMock).toHaveBeenLastCalledWith('/api/v1/sessions/a%2Fb/simulation-speed',
      expect.objectContaining({ method: 'PUT', body: JSON.stringify({ speed: 10 }) }))
  })
})
