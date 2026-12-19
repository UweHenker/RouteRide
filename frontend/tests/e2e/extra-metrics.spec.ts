import { expect, test } from './fixtures'
import path from 'node:path'
import { openImport, stopTraining } from './uiHelpers'

test('third metric column shows FTMS sensors and original power estimate, with responsive geometry', async ({ page, request }) => {
  await page.setViewportSize({ width: 1920, height: 1080 })
  try {
    await page.goto('/')
    const dialog = await openImport(page)
    await dialog.getByRole('button', { name: 'Zurück zum Training' }).click()
    await page.getByRole('button', { name: 'Bluetooth-Testtrainer suchen', exact: true }).click()
    await page.getByLabel('Trainer für die nächste Fahrt').selectOption({ label: 'Bluetooth-Testtrainer (simuliert)' })
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    // Leaving the dialog aborts a running import, so wait until the route has been read.
    await expect(page.getByRole('dialog').getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
    await page.getByRole('button', { name: 'Zurück zum Training' }).click()
    await page.getByRole('button', { name: 'Training vorbereiten', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    const field = (label: string) => page.locator('.main-metrics > div').filter({ has: page.locator('dt', { hasText: new RegExp('^' + label.replace(/[()]/g, '\\$&') + '$') }) })
    await expect(field('Trittfrequenz').locator('dd')).toHaveText('80,0 U/min')
    await expect(field('Leistung').locator('dd')).toHaveText('150,0 W')
    await expect(field('Herzfrequenz').locator('dd')).toHaveText('120,0 bpm')
    await expect(field('Originalleistung (geschätzt)').locator('dd')).toHaveText(/^≈ \d+ W$/)
    const left = (await field('Gefahrene Distanz').boundingBox())!, middle = (await field('Restdistanz').boundingBox())!
    for (const [i, label] of ['Trittfrequenz', 'Leistung', 'Herzfrequenz', 'Originalleistung (geschätzt)'].entries()) {
      const box = (await field(label).boundingBox())!
      expect(box.x).toBeGreaterThan(middle.x + middle.width)
      if (i === 0) expect(box.y).toBe(left.y)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1920)
    await page.screenshot({ path: 'test-results/third-metric-column.png' })
    await page.getByRole('button', { name: 'Training starten', exact: true }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).elapsed_s).toBeGreaterThan(1)
    await page.getByRole('button', { name: 'Pause', exact: true }).click()
    const before = await field('Originalleistung (geschätzt)').innerText()
    await page.waitForTimeout(1200)
    expect(await field('Originalleistung (geschätzt)').innerText()).toBe(before)
    for (const width of [1280, 768, 390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
  } finally { await stopTraining(page) }
})
