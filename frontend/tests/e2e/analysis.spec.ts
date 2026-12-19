import { expect, test } from './fixtures'
import path from 'node:path'
import fs from 'node:fs/promises'
import { openImport, openHistory } from './uiHelpers'

test('terminal training balance and saved pulse chart use the recorded ride across pause and reload', async ({ page, request }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1920, height: 1080 })
  let sid: string | undefined
  try {
    await page.goto('/')
    const dialog = await openImport(page)
    await dialog.getByRole('button', { name: 'Zurück zum Training' }).click()
    await page.getByRole('button', { name: 'Bluetooth-Testtrainer suchen', exact: true }).click()
    await page.getByLabel('Trainer für die nächste Fahrt').selectOption({ label: 'Bluetooth-Testtrainer (simuliert)' })
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    // Leaving the dialog aborts a running import, so wait until the route has been read.
    await expect(page.getByRole('dialog').getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
    await page.getByRole('button', { name: 'Zurück zum Training' }).click()
    await page.getByRole('button', { name: 'Training vorbereiten', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Zusammenfassung', exact: true })).toHaveCount(0)
    await page.getByRole('button', { name: 'Training starten', exact: true }).click()
    const current = async () => (await (await request.get('/api/v1/sessions/current')).json())
    sid = (await current()).id
    await expect.poll(async () => (await current()).elapsed_s).toBeGreaterThanOrEqual(2)
    await page.getByRole('button', { name: 'Pause', exact: true }).click()
    const paused = (await current()).elapsed_s
    await page.waitForTimeout(1200)
    expect((await current()).elapsed_s).toBe(paused)
    await page.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
    await expect.poll(async () => (await current()).elapsed_s).toBeGreaterThan(paused + 1)
    // #176: the summary opens by itself after the stop.
    await page.getByRole('button', { name: 'Training beenden', exact: true }).click()
    await page.getByRole('dialog', { name: 'Training beenden?' }).getByRole('button', { name: 'Training endgültig beenden' }).click()
    const balance = page.getByRole('dialog', { name: 'Zusammenfassung', exact: true })
    await expect(balance).toBeVisible()
    // The analysis client allows up to 20 s for the final history write.
    await expect(balance.getByText('150,0 W', { exact: true })).toBeVisible({ timeout: 20_000 })
    await expect(balance.getByText('80,0 U/min', { exact: true })).toBeVisible()
    await expect(balance.getByText('120,0 bpm', { exact: true })).toHaveCount(2)
    await expect.poll(async () => (await request.get(`/api/v1/history/${sid}/analysis`)).status()).toBe(200)
    const report = await (await request.get(`/api/v1/history/${sid}/analysis`)).json()
    expect(report.work_kj).toBeCloseTo(.15 * report.active_s, 7)
    expect(report.power.coverage_pct).toBeCloseTo(100)
    expect(report.heart_rate.average).toBeCloseTo(120, 6)
    expect(report.max_heart_rate_bpm).toBe(120)
    expect(report.recording_incomplete).toBe(false)
    const summary = balance.getByRole('region', { name: 'Zusammenfassung', exact: true })
    for (const label of ['Trainingszeit', 'Distanz', 'Ø Geschwindigkeit', 'Höhenmeter', 'Ø Trittfrequenz']) {
      await expect(summary.getByText(label, { exact: true })).toBeVisible()
    }
    await expect(summary.getByText('80 U/min', { exact: true })).toBeVisible()
    expect(report.average_speed_mps).toBeCloseTo(report.distance_m / report.active_s, 6)
    const pdfEvent = page.waitForEvent('download')
    await summary.getByRole('link', { name: 'Als PDF speichern' }).click()
    const pdf = await pdfEvent
    expect(pdf.suggestedFilename()).toMatch(/^routeride-zusammenfassung-\d{4}-\d\d-\d\d\.pdf$/)
    expect((await fs.readFile((await pdf.path())!)).subarray(0, 8).toString('latin1')).toBe('%PDF-1.4')
    await page.screenshot({ path: 'test-results/training-analysis.png' })
    for (const width of [768, 390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      expect(await balance.evaluate(n => n.scrollWidth <= n.clientWidth)).toBe(true)
    }
    await balance.getByRole('button', { name: 'Zusammenfassung schließen' }).click()
    await page.reload()
    const history = await openHistory(page)
    await history.getByRole('button', { name: /Details zu/ }).first().click()
    await expect(history.getByRole('region', { name: 'Trainingsbilanz', exact: true }).getByText('150,0 W')).toBeVisible()
    await expect(history.getByRole('img', { name: 'Herzfrequenzverlauf über aktive Trainingszeit' })).toBeVisible()
    const downloadEvent = page.waitForEvent('download')
    await history.getByRole('link', { name: 'CSV herunterladen' }).click()
    const csv = await downloadEvent
    expect((await fs.readFile((await csv.path())!, 'utf8'))).toContain('heart_rate_bpm')
    expect((await request.get(`/api/v1/history/${sid}/fit`)).status()).toBe(200)
    await history.getByRole('button', { name: 'Trainingshistorie schließen' }).click()
    expect((await current()).state).toBe('finished')
  } finally {
    const state = await (await request.get('/api/v1/sessions/current')).json()
    if (state && ['ready', 'running', 'paused'].includes(state.state)) {
      await request.post(`/api/v1/sessions/${state.id}/actions`, { data: { action: 'stop' } })
    }
  }
})
