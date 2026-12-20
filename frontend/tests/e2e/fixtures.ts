import { test as base, expect } from '@playwright/test'

// All default contexts use local tiles, including popups. Individual error/counting
// tests override this route; the two extra LAN contexts stub requests explicitly.
export const test = base.extend({
  context: async ({ context }, runContext) => {
    await context.route('https://tile.openstreetmap.org/**', route => route.fulfill({
      contentType: 'image/png', body: Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aOc8AAAAASUVORK5CYII=', 'base64'),
    }))
    // Never query the public OpenStreetMap place service (#194); tests that need places override this.
    await context.route('https://overpass-api.de/**', route => route.fulfill({
      contentType: 'application/json', body: JSON.stringify({ elements: [] }) }))
    await runContext(context)
  },
})
export { expect }
export type { Locator, Page } from '@playwright/test'
