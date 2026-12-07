import { openTool } from './uiHelpers'
import { expect, test, type Locator } from './fixtures'

async function speed(region: Locator) {
  const text = await region.locator('dl > div').filter({ hasText: 'Geschwindigkeit' }).locator('dd').innerText()
  return Number(text.replace(' km/h', '').replace(',', '.'))
}

test('calculates flat and uphill motion through the real physics API', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 })
  await page.goto('/')
  const dialog = await openTool(page, 'Fahrphysik ausprobieren')
  const region = dialog.getByRole('region', { name: 'Fahrphysik ausprobieren' })
  await region.getByLabel('Ausgangsgeschwindigkeit (km/h)').fill('18')
  await region.getByRole('button', { name: 'Fahrt berechnen' }).click()
  await expect(region.getByText('10,0 Sekunden berechnet.')).toBeVisible()
  const flatSpeed = await speed(region)
  expect(flatSpeed).toBeGreaterThan(18)
  await region.getByLabel('Streckensteigung (%)').fill('5')
  await region.getByRole('button', { name: 'Fahrt berechnen' }).click()
  await expect(region.getByText('10,0 Sekunden berechnet.')).toBeVisible()
  expect(await speed(region)).toBeLessThan(flatSpeed)
})

test('zero watts coast downhill while a missing power value blocks progress', async ({ page }) => {
  await page.goto('/')
  const dialog = await openTool(page, 'Fahrphysik ausprobieren')
  const region = dialog.getByRole('region', { name: 'Fahrphysik ausprobieren' })
  await region.getByLabel('Leistung (W)').fill('0')
  await region.getByLabel('Streckensteigung (%)').fill('-5')
  await region.getByRole('button', { name: 'Fahrt berechnen' }).click()
  await expect(region.getByText('10,0 Sekunden berechnet.')).toBeVisible()
  expect(await speed(region)).toBeGreaterThan(0)
  await region.getByRole('checkbox', { name: 'Leistungswert fehlt' }).check()
  await region.getByRole('button', { name: 'Fahrt berechnen' }).click()
  await expect(region.getByText('Berechnung angehalten: Leistungswert fehlt.')).toBeVisible()
  await expect(region.getByText('0,0 m', { exact: true })).toBeVisible()
  expect(await speed(region)).toBe(0)
})
