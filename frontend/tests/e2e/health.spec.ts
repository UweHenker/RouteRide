import { expect, test } from '@playwright/test'

test('frontend reaches the real local API through the proxy', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'RouteRide' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Verbindung', exact: true }).getByRole('status')).toHaveText('Backend erreichbar')
})

test('frontend reports backend failure and recovers', async ({ page }) => {
  await page.route('**/api/v1/health', route => route.fulfill({ status: 503, body: '{}' }))
  await page.goto('/')
  await expect(page.getByRole('region', { name: 'Verbindung', exact: true }).getByRole('status')).toContainText('Backend nicht erreichbar')
  await page.unroute('**/api/v1/health')
  await page.getByRole('button', { name: 'Erneut prüfen' }).click()
  await expect(page.getByRole('region', { name: 'Verbindung', exact: true }).getByRole('status')).toHaveText('Backend erreichbar')
})
