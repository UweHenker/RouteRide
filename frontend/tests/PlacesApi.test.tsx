import { afterEach, describe, expect, it, vi } from 'vitest'

const actual = await vi.importActual<typeof import('../src/api/places')>('../src/api/places')
afterEach(() => actual.clearPlaceCache())
const AREA = { boxes: '49.9,8.1,50.2,8.4', centre: '50.05,8.25' }

describe('place lookup over the backend (#194, ADR 0050)', () => {
  it('asks the local backend with the coarse boxes only and keeps the answer for the page', async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ elements: [
      { type: 'node', lat: 50, lon: 8, tags: { place: 'village', name: 'Dorf' } }] }))))
    vi.stubGlobal('fetch', fetch)
    const first = await actual.loadPlaces(AREA)
    expect(first.places.map(p => p.name)).toEqual(['Dorf'])
    const [url] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/v1/places?boxes=49.9%2C8.1%2C50.2%2C8.4&centre=50.05%2C8.25')
    await actual.loadPlaces(AREA)
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it('passes on the reason from the backend instead of showing no signs silently', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: {
      code: 'place_service_unavailable', message: 'Ortsdienst nicht erreichbar (overpass-api.de: HTTP 504).' } }),
    { status: 503 }))))
    await expect(actual.loadPlaces(AREA)).rejects.toThrow('overpass-api.de: HTTP 504')
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('busy', { status: 502 }))))
    await expect(actual.loadPlaces({ ...AREA, centre: '50.15,8.25' })).rejects.toThrow('502')
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('{"remark":"x"}'))))
    await expect(actual.loadPlaces({ ...AREA, centre: '50.25,8.25' })).rejects.toThrow('Ungültige Antwort')
  })
})
