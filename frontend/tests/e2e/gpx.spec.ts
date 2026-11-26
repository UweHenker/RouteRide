import { expect, test } from '@playwright/test'
import path from 'node:path'

test('imports a GPX file and explains missing elevations and segment boundaries', async ({ page }) => {
  await page.goto('/')
  const region = page.getByRole('region', { name: 'GPX-Datei einlesen' })
  await region.getByLabel('GPX-Datei auswählen').setInputFiles(
    path.resolve('../fixtures/gpx/synthetic-track.gpx'),
  )
  await region.getByRole('button', { name: 'GPX einlesen' }).click()
  await expect(region.getByRole('heading', { name: 'Synthetische Teststrecke' })).toBeVisible()
  await expect(region.getByText('Datei erfolgreich eingelesen.')).toBeVisible()
  await expect(region.getByText(/Höhen fehlen/)).toBeVisible()
  await expect(region.getByText(/noch nicht dauerhaft gespeichert/)).toBeVisible()
  await expect(region.locator('dl > div').filter({ hasText: 'Tracks' }).locator('dd')).toHaveText('1')
  await expect(region.locator('dl > div').filter({ hasText: 'Segmente' }).locator('dd')).toHaveText('2')
  await expect(region.locator('dl > div').filter({ hasText: 'Trackpunkte' }).locator('dd')).toHaveText('4')
})

test('reports malformed XML then accepts a valid retry', async ({ page }) => {
  await page.goto('/')
  const region = page.getByRole('region', { name: 'GPX-Datei einlesen' })
  await region.getByLabel('GPX-Datei auswählen').setInputFiles({
    name: 'broken.gpx', mimeType: 'application/gpx+xml', buffer: Buffer.from('<broken'),
  })
  await region.getByRole('button', { name: 'GPX einlesen' }).click()
  await expect(region.getByRole('alert')).toContainText('ungültiges XML')
  await region.getByLabel('GPX-Datei auswählen').setInputFiles(
    path.resolve('../fixtures/gpx/synthetic-track.gpx'),
  )
  await region.getByRole('button', { name: 'GPX einlesen' }).click()
  await expect(region.getByText('Datei erfolgreich eingelesen.')).toBeVisible()
  await expect(region.getByRole('alert')).toHaveCount(0)
})
