import { expect, test } from './fixtures'
import path from 'node:path'
import { openImport, pauseTraining, stopTraining } from './uiHelpers'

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
    await expect(field('Trittfrequenz').locator('dd')).toHaveText('80 U/min')
    await expect(field('Leistung').locator('dd')).toHaveText('150 W')
    await expect(field('Herzfrequenz').locator('dd')).toHaveText('120,0 bpm')
    await expect(field('Originalleistung (geschätzt)').locator('dd')).toHaveText(/^≈ \d+ W$/)
    // #204: sensors in the value tiles right of the map, the estimate in the comparison card above them.
    const map = (await page.locator('.route-map').boundingBox())!
    const power = (await field('Leistung').boundingBox())!, speed = (await field('Geschwindigkeit').boundingBox())!
    const cadence = (await field('Trittfrequenz').boundingBox())!, estimate = (await field('Originalleistung (geschätzt)').boundingBox())!
    for (const box of [power, speed, cadence, estimate]) expect(box.x).toBeGreaterThan(map.x + map.width)
    expect(Math.abs(power.y - speed.y)).toBeLessThanOrEqual(1)
    expect(cadence.y).toBeGreaterThan(power.y + power.height)
    expect(estimate.y + estimate.height).toBeLessThan(power.y)
    for (const [label, source] of [['Leistung', 'gemessen'], ['Herzfrequenz', 'gemessen'], ['Originalleistung (geschätzt)', 'geschätzt']]) {
      await expect(field(label).locator('dt')).toHaveAttribute('data-source', source)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1920)
    await page.screenshot({ path: 'test-results/third-metric-column.png' })
    await page.getByRole('button', { name: 'Training starten', exact: true }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).elapsed_s).toBeGreaterThan(1)
    await pauseTraining(page, request)
    await expect(page.getByText('Pausiert', { exact: true })).toBeVisible()
    const before = await field('Originalleistung (geschätzt)').innerText()
    await page.waitForTimeout(1200)
    expect(await field('Originalleistung (geschätzt)').innerText()).toBe(before)
    for (const width of [1280, 768, 390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
  } finally { await stopTraining(page) }
})
