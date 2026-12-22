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

// No test asks the backend for places (#194); tests that need places set an answer.
vi.mock('../src/api/places', () => ({ loadPlaces: vi.fn(() => Promise.resolve({ places: [], country: null })),
  loadSignposts: vi.fn(() => Promise.resolve([])),
  clearPlaceCache: vi.fn(), reportPlaceSignEvent: vi.fn(), PLACE_LOOKUP_TIMEOUT_MS: 150_000 }))
