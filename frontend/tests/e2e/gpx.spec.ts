import { openImport } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'

test('imports a GPX file and explains missing elevations and segment boundaries', async ({ page }) => {
  await page.goto('/')
  await openImport(page)
  const region = page.getByRole('region', { name: 'GPX-/FIT-Datei einlesen' })
  await region.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(
    path.resolve('../fixtures/gpx/synthetic-track.gpx'),
  )
  await region.getByRole('button', { name: 'Datei einlesen' }).click()
  await expect(region.getByRole('heading', { name: 'Synthetische Teststrecke' })).toBeVisible()
  await expect(region.getByText('Datei erfolgreich eingelesen.')).toBeVisible()
  await expect(region.getByText(/Höhen fehlen/)).toBeVisible()
  await expect(region.getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
  await expect(region.locator('dl > div').filter({ hasText: 'Tracks' }).locator('dd')).toHaveText('1')
  await expect(region.locator('dl > div').filter({ hasText: 'Segmente' }).locator('dd')).toHaveText('2')
  await expect(region.locator('dl > div').filter({ hasText: 'Trackpunkte' }).locator('dd')).toHaveText('4')
})

test('reports malformed XML then accepts a valid retry', async ({ page }) => {
  await page.goto('/')
  await openImport(page)
  const region = page.getByRole('region', { name: 'GPX-/FIT-Datei einlesen' })
  await region.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles({
    name: 'broken.gpx', mimeType: 'application/gpx+xml', buffer: Buffer.from('<broken'),
  })
  await region.getByRole('button', { name: 'Datei einlesen' }).click()
  await expect(region.getByRole('alert')).toContainText('ungültiges XML')
  await region.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(
    path.resolve('../fixtures/gpx/synthetic-track.gpx'),
  )
  await region.getByRole('button', { name: 'Datei einlesen' }).click()
  await expect(region.getByText('Datei erfolgreich eingelesen.')).toBeVisible()
  await expect(region.getByRole('alert')).toHaveCount(0)
})


test('shows the calculated hill profile and lets the rider inspect its grade', async ({ page }) => {
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(
    path.resolve('../fixtures/gpx/synthetic-profile.gpx'),
  )
  await page.getByRole('button', { name: 'Datei einlesen' }).click()
  await expect(page.getByRole('heading', { name: 'Streckenprofil', exact: true })).toBeVisible()
  await expect(page.locator('dd').filter({ hasText: /^1,00 km$/ })).toBeVisible()
  await expect(page.locator('dd').filter({ hasText: /^20 m$/ })).toBeVisible()
  await expect(page.getByRole('img', { name: /Höhenprofil der importierten Strecke/ })).toBeVisible()
  const slider = page.getByRole('slider', { name: 'Profilpunkt ansehen' })
  await slider.focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText(/Höhe: 110 m · Steigung: 4 %/)).toBeVisible()
  await page.keyboard.press('End')
  await expect(page.getByText(/Steigung: -4 %/)).toBeVisible()
})
