import { afterEach, describe, expect, it, vi } from 'vitest'

const actual = await vi.importActual<typeof import('../src/api/places')>('../src/api/places')
afterEach(() => actual.clearPlaceCache())

describe('place service request (#194)', () => {
  it('posts the query without referrer or cookies and keeps the answer for the program run', async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ elements: [
      { type: 'node', lat: 50, lon: 8, tags: { place: 'village', name: 'Dorf' } }] }))))
    vi.stubGlobal('fetch', fetch)
    const first = await actual.loadPlaces('[out:json];node(1,2,3,4);out;')
    expect(first.places.map(p => p.name)).toEqual(['Dorf'])
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe(actual.OVERPASS_URL)
    expect(init).toMatchObject({ method: 'POST', referrerPolicy: 'no-referrer', credentials: 'omit' })
    expect(String(init.body)).toContain('data=%5Bout%3Ajson%5D')
    await actual.loadPlaces('[out:json];node(1,2,3,4);out;')
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it('reports failed and malformed answers instead of showing no signs silently', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('busy', { status: 429 }))))
    await expect(actual.loadPlaces('a')).rejects.toThrow('429')
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('<html>'))))
    await expect(actual.loadPlaces('b')).rejects.toThrow()
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('{"remark":"timeout"}'))))
    await expect(actual.loadPlaces('c')).rejects.toThrow('Ungültige Antwort')
  })
})
