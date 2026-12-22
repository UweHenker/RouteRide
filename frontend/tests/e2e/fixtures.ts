import { test as base, expect } from '@playwright/test'

// All default contexts use local tiles, including popups. Individual error/counting
// tests override this route; the two extra LAN contexts stub requests explicitly.
export const test = base.extend({
  context: async ({ context }, runContext) => {
    await context.route('https://tile.openstreetmap.org/**', route => route.fulfill({
      contentType: 'image/png', body: Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aOc8AAAAASUVORK5CYII=', 'base64'),
    }))
    // Place names come from the backend (ADR 0050), which has no place service in tests; answer with
    // no places by default. Tests that need places override this.
    await context.route('**/api/v1/places?**', route => route.fulfill({
      contentType: 'application/json', body: JSON.stringify({ elements: [] }) }))
    // Road signposts (ADR 0055) likewise: no signposted roads by default.
    await context.route('**/api/v1/signposts?**', route => route.fulfill({
      contentType: 'application/json', body: JSON.stringify({ elements: [] }) }))
    await runContext(context)
  },
})
export { expect }
export type { Locator, Page } from '@playwright/test'
