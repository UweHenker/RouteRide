import { describe, expect, it, vi } from 'vitest'
import { saveTraining, exitApplication } from '../src/api/application'
const id = '11111111-1111-4111-8111-111111111111'
const response = (data: unknown, status = 200) => ({ ok: status < 400, json: async () => data })
describe('explicit save and exit API', () => {
  it('polls a sequence checkpoint without adding another ride', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(response({ session_id: id, sequence: 3 }, 202))
      .mockResolvedValueOnce(response({ session_id: id, sequence: 3, persisted: false, failed: false }))
      .mockResolvedValue(response({ session_id: id, sequence: 3, persisted: true, failed: false }))
    vi.stubGlobal('fetch', fetch)
    await saveTraining(id, new AbortController().signal)
    expect(fetch).toHaveBeenCalledTimes(3)
    expect(fetch.mock.calls[0][1].method).toBe('POST')
    expect(fetch.mock.calls[1][1].method).toBeUndefined()
  })
  it('rejects a failed persistence confirmation', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response({ session_id: id, sequence: 1 }, 202))
      .mockResolvedValue(response({ session_id: id, sequence: 1, persisted: false, failed: true })))
    await expect(saveTraining(id, new AbortController().signal)).rejects.toThrow('unvollständig')
  })
  it.each([{ session_id: id, sequence: 0 }, { session_id: id, sequence: 100001 }, { session_id: 'wrong', sequence: 1 }])(
    'rejects invalid checkpoint identities and limits', async value => {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(value, 202)))
      await expect(saveTraining(id, new AbortController().signal)).rejects.toThrow('Ungültiger Speichercheckpoint')
    })
  it('rejects malformed status responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response({ session_id: id, sequence: 1 }, 202))
      .mockResolvedValue(response({ session_id: id, sequence: 2, persisted: true, failed: false })))
    await expect(saveTraining(id, new AbortController().signal)).rejects.toThrow('Ungültige Speicherbestätigung')
  })
  it('sends the expected session when asking to exit', async () => {
    const fetch = vi.fn().mockResolvedValue(response({ server_shutdown: true }))
    vi.stubGlobal('fetch', fetch)
    expect(await exitApplication(id, new AbortController().signal)).toBe(true)
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ expected_session_id: id })
  })
  it('rejects failed or malformed exit responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response({ detail: { message: 'Noch nicht gespeichert.' } }, 503))
      .mockResolvedValue(response({ server_shutdown: 'true' })))
    await expect(exitApplication(null, new AbortController().signal)).rejects.toThrow('Noch nicht gespeichert')
    await expect(exitApplication(null, new AbortController().signal)).rejects.toThrow('Ungültige Bestätigung')
  })
})
