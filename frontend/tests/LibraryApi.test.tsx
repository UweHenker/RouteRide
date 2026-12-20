import { describe, expect, it, vi } from 'vitest'
import { deleteRoute, listRoutes, loadRoute, saveRoute } from '../src/api/library'
import { prepareSavedTraining } from '../src/api/sessions'
import { savedRoute } from './libraryFixture'
import { profile } from './profileFixture'
import { readySession } from './trainingFixture'

const signal = () => new AbortController().signal
const response = (data: unknown, ok = true, status = 200) => ({ ok, status, json: async () => data })
describe('route library API', () => {
  it('lists metadata, loads profile, saves explicitly and deletes with correct methods', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response({ routes: [savedRoute], next_offset: null }))
      .mockResolvedValueOnce(response({ route: savedRoute, profile, warnings: [] }))
      .mockResolvedValueOnce(response({ route: savedRoute, created: false }))
      .mockResolvedValueOnce(response(null, true, 204))
    vi.stubGlobal('fetch', fetchMock)
    expect((await listRoutes(25, signal())).routes).toEqual([savedRoute])
    expect((await loadRoute(savedRoute.id, signal())).profile).toEqual(profile)
    const file = new File(['gpx'], 'test.gpx')
    expect((await saveRoute(file, signal())).created).toBe(false)
    await deleteRoute(savedRoute.id, signal())
    expect(fetchMock.mock.calls.map(c => [c[0], c[1].method])).toEqual([
      ['/api/v1/routes?limit=25&offset=25', 'GET'], ['/api/v1/routes/' + savedRoute.id, 'GET'],
      ['/api/v1/routes/saved', 'POST'], ['/api/v1/routes/' + savedRoute.id, 'DELETE'],
    ])
    expect(fetchMock.mock.calls[2][1].body).toBe(file)
  })
  it.each([
    { routes: [{ ...savedRoute, id: '../file' }], next_offset: null },
    { routes: [{ ...savedRoute, distance_m: Infinity }], next_offset: null },
    { routes: [{ ...savedRoute, byte_size: 0 }], next_offset: null },
    { routes: Array(26).fill(savedRoute), next_offset: null },
    { routes: [savedRoute], next_offset: 0 },
  ])('rejects malformed metadata and pages', async data => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    await expect(listRoutes(0, signal())).rejects.toThrow('Ungültige Bibliotheksantwort')
  })
  it('rejects wrong route IDs and malformed profiles and save results', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ route: savedRoute, profile: {}, warnings: [] })))
    await expect(loadRoute(savedRoute.id, signal())).rejects.toThrow('Ungültige Streckenantwort')
    await expect(saveRoute(new File(['x'], 'x.gpx'), signal())).rejects.toThrow('Ungültige Speicherantwort')
  })
  it('preserves the deletion conflict message from the server', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ detail: { message: 'Training zuerst beenden.' } }, false, 409)))
    await expect(deleteRoute(savedRoute.id, signal())).rejects.toThrow('Training zuerst beenden.')
  })
  it('prepares by saved ID and segment without uploading a file', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ ...readySession, route_id: savedRoute.id }))
    vi.stubGlobal('fetch', fetchMock)
    expect((await prepareSavedTraining(savedRoute.id, 1, 2, signal())).route_id).toBe(savedRoute.id)
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions/from-route', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ route_id: savedRoute.id, track_index: 1, segment_index: 2 }),
    }))
  })
  it('sends the start position of a continued ride (ADR 0046)', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ ...readySession, route_id: savedRoute.id, start_offset_m: 412.5 }))
    vi.stubGlobal('fetch', fetchMock)
    expect((await prepareSavedTraining(savedRoute.id, 0, 0, signal(), undefined, 412.5)).start_offset_m).toBe(412.5)
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions/from-route', expect.objectContaining({
      body: JSON.stringify({ route_id: savedRoute.id, track_index: 0, segment_index: 0, start_offset_m: 412.5 }),
    }))
  })
})
