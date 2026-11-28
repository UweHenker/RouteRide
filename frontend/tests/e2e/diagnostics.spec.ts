import { expect, test } from './fixtures'
import path from 'node:path'
import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import fs from 'node:fs/promises'

test('diagnostics export a cached technical snapshot without private route data', async ({ page }) => {
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-mvp.gpx'))
    await page.getByRole('button', { name: 'Datei einlesen', exact: true }).click()
    await prepareInWindow(page)
    await page.getByRole('button', { name: 'Einstellungen', exact: true }).click()
    await page.getByText('Trainerdiagnose und Bericht', { exact: true }).click()
    const region = page.getByRole('region', { name: 'Trainerdiagnose', exact: true })
    await expect(region.getByText('MockTrainer', { exact: true })).toBeVisible()
    await region.getByRole('button', { name: 'Diagnose aktualisieren' }).click()
    const wait = page.waitForEvent('download')
    await region.getByRole('button', { name: 'Diagnosebericht herunterladen' }).click()
    const download = await wait
    const data = JSON.parse(await fs.readFile((await download.path())!, 'utf8'))
    expect(data.format).toBe('routeride-trainer-diagnostics')
    expect(data.trainer.source).toBe('mock')
    for (const privateKey of ['route_name', 'latitude', 'longitude', 'device_id', 'settings', 'route_id']) {
      expect(JSON.stringify(data)).not.toContain(privateKey)
    }
    await page.getByRole('button', { name: 'Einstellungen schließen', exact: true }).click()
  } finally { await stopTraining(page) }
})
