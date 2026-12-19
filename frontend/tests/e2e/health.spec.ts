import { expect, test } from './fixtures'

test('frontend reaches the real local API without a status line or remote link (ADR 0041)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'RouteRide', level: 1 })).toBeVisible()
  await expect(page.getByText('Backend erreichbar')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Erneut prüfen' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: /iPhone/ })).toHaveCount(0)
  await expect(page.getByRole('dialog')).toHaveCount(0)
})

test('an unreachable backend asks for a restart and recovers on request', async ({ page }) => {
  await page.route('**/api/v1/health', route => route.fulfill({ status: 503, body: '{}' }))
  await page.goto('/')
  const dialog = page.getByRole('dialog', { name: 'RouteRide-Backend nicht erreichbar' })
  await expect(dialog).toContainText('über das Startmenü öffnen')
  await page.unroute('**/api/v1/health')
  await dialog.getByRole('button', { name: 'Erneut verbinden' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByLabel('Programmversion')).toContainText('Version')
})
