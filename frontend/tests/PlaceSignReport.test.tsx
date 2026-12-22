import { afterEach, describe, expect, it, vi } from 'vitest'

// The setup file replaces the places API; this file tests the real report helper (#219).
const actual = await vi.importActual<typeof import('../src/api/places')>('../src/api/places')
const { MAX_LOGGED_ENTRIES, MAX_LOGGED_MESSAGE_LENGTH, placeSignReport, reportPlaceSignEvent } = actual

describe('place-name sign report (#219)', () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

  it('sends whole metres and stays within the bounds the backend accepts', () => {
    const entries_m = Array.from({ length: MAX_LOGGED_ENTRIES + 5 }, (_, i) => i * 100.4)
    const data = placeSignReport({ event: 'data', places: 3, entries: entries_m.length, entries_m, country: null })
    expect(data.entries_m).toHaveLength(MAX_LOGGED_ENTRIES)
    expect((data.entries_m as number[])[1]).toBe(100)
    expect(data.entries).toBe(MAX_LOGGED_ENTRIES + 5)
    expect(JSON.parse(JSON.stringify(data))).not.toHaveProperty('country')
    expect(placeSignReport({ event: 'missed', reason: 'jump', entry_m: 400.6, position_m: 700.2, from_m: -0.3 }))
      .toEqual({ event: 'missed', reason: 'jump', entry_m: 401, position_m: 700, from_m: 0 })
    expect((placeSignReport({ event: 'data_failed', message: 'x'.repeat(400) }).message as string))
      .toHaveLength(MAX_LOGGED_MESSAGE_LENGTH)
  })
  it('posts the report and warns instead of failing silently when it is lost', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockRejectedValueOnce(new Error('offline'))
    vi.stubGlobal('fetch', fetch)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    reportPlaceSignEvent({ event: 'shown', entry_m: 400, position_m: 440 })
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
    const [url, init] = fetch.mock.calls[0]
    expect(url).toBe('/api/v1/places/events')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ event: 'shown', entry_m: 400, position_m: 440 })
    expect(warn).not.toHaveBeenCalled()
    reportPlaceSignEvent({ event: 'shown', entry_m: 400, position_m: 440 })
    await vi.waitFor(() => expect(warn).toHaveBeenCalledWith('Ortsschild-Protokoll nicht geschrieben', expect.any(Error)))
  })
})
