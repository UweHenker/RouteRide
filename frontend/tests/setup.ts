import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
// jsdom has SVG elements but omits Leaflet's SVG capability probe.
Object.defineProperty(SVGSVGElement.prototype, 'createSVGRect', {
  configurable: true, value: () => ({}),
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

// jsdom does not implement native modal dialog behavior.
HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
HTMLDialogElement.prototype.close = function () { this.removeAttribute('open') }

// No test reaches the public OpenStreetMap place service (#194); tests that need places set an answer.
vi.mock('../src/api/places', () => ({ loadPlaces: vi.fn(() => Promise.resolve({ places: [], country: null })),
  clearPlaceCache: vi.fn(), OVERPASS_URL: 'https://overpass-api.de/api/interpreter', PLACE_QUERY_TIMEOUT_MS: 90_000 }))
