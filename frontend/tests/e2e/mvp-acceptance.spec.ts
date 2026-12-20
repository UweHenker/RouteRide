import { expect, test } from './fixtures'
import { closeSummary, openImport, openHistory, prepareInWindow, setLoadMode } from './uiHelpers'
import { readFile } from 'node:fs/promises'
import path from 'node:path'

test('RR-13: saved GPX completes with gears, pause, reload, history and identical CSV', async ({ page, request }, testInfo) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1920, height: 1080 })
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  let routeId: string | undefined
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-mvp.gpx'))
    await page.getByRole('button', { name: 'In Bibliothek speichern' }).click()
    // An earlier ride from this file may already have kept it in the library (ADR 0048).
    await expect(page.getByText(/^(Strecke in der Bibliothek gespeichert|Diese Datei ist bereits in der Bibliothek gespeichert)\.$/)).toBeVisible()
    const routes = (await (await request.get('/api/v1/routes')).json()).routes
    routeId = routes.find((route: { name: string }) => route.name === 'RR-13 synthetische Abnahmefahrt')?.id
    expect(routeId).toBeTruthy()
    await page.reload()
    await openImport(page)
    await page.getByRole('region', { name: 'Streckenbibliothek' })
      .getByRole('button', { name: 'Strecke auswählen: RR-13 synthetische Abnahmefahrt', exact: true }).click()
    expect(await page.getByLabel('GPX-/FIT-Datei auswählen').inputValue()).toBe('')
    await prepareInWindow(page)

    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await expect(training.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    const prepared = await (await request.get('/api/v1/sessions/current')).json()
    expect(prepared.route_id).toBe(routeId)
    expect(prepared.original.status).toBe('available')
    expect(prepared.trainer_type).toBe('mock')
    const sid: string = prepared.id
    await expect(training.locator('.leaflet-control-scale-line')).toHaveText('500 m')
    await setLoadMode(request, 'mock_gear')
    await training.getByRole('button', { name: 'Training starten' }).click()
    await expect(training.locator('.live-profile-marker')).toBeVisible()
    await expect(training.locator('.original-profile-marker')).toBeVisible()
    // #173: shifting is done by the Zwift Click through the gear endpoint, not by on-screen buttons.
    expect((await request.post('/api/v1/sessions/' + sid + '/gear', { data: { direction: 1 } })).ok()).toBe(true)
    await expect(training.getByLabel('Aktueller Gang')).toHaveText(/^(Manuell · )?Gang 11 \/ 30$/)
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(0)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
    const paused = await (await request.get('/api/v1/sessions/current')).json()
    expect(paused.load.applied_torque_nm).toBe(0)
    await page.reload()
    await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
    await page.waitForTimeout(1200)
    const restored = await (await request.get('/api/v1/sessions/current')).json()
    expect(restored.id).toBe(sid)
    expect(restored.distance_m).toBe(paused.distance_m)
    expect(restored.elapsed_s).toBe(paused.elapsed_s)
    expect(restored.original).toEqual(paused.original)
    expect((await request.post('/api/v1/sessions/' + sid + '/gear', { data: { direction: 1 } })).status()).toBe(409)
    await training.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
    await expect(training.getByLabel('Aktueller Gang')).toHaveText(/^(Manuell · )?Gang 11 \/ 30$/)

    await expect(training.getByText('Streckenziel erreicht.', { exact: true })).toBeVisible({ timeout: 45_000 })
    await closeSummary(page)
    const final = await (await request.get('/api/v1/sessions/current')).json()
    expect(final.distance_m).toBe(final.length_m)
    expect(final.remaining_m).toBe(0)
    expect(final.stop_confirmed).toBe(true)
    expect(final.load.hardware_validated).toBe(false)
    await expect(training.getByRole('button', { name: 'Training starten' })).toBeDisabled()
    await training.getByRole('button', { name: 'Speichern', exact: true }).click()
    await expect(training.getByText('Aktueller Trainingsstand wurde lokal gespeichert.', { exact: true })).toBeVisible()
    await page.reload()
    const history = await openHistory(page)
    const row = history.locator('.history-list > li').filter({ hasText: 'RR-13 synthetische Abnahmefahrt' })
    await expect(row).toContainText('Ziel erreicht')
    await row.getByRole('button', { name: /Details zu/ }).click()
    await expect(history.getByRole('img', { name: 'Leistungsverlauf über aktive Trainingszeit' })).toBeVisible()
    const downloaded = page.waitForEvent('download')
    await history.getByRole('link', { name: 'CSV herunterladen' }).click()
    const download = await downloaded
    expect(download.suggestedFilename()).toBe('routeride-' + sid + '.csv')
    const csv = await readFile((await download.path())!)
    const exported = await request.get('/api/v1/history/' + sid + '/csv')
    expect(exported.status()).toBe(200)
    expect(csv.equals(await exported.body())).toBe(true)
    const text = csv.toString('utf8')
    expect(text).toContain(sid)
    expect(text).toContain('mock_gear')
    expect(text).toContain('paused')
    expect(text).toContain('finished')
    const detail = await (await request.get('/api/v1/history/' + sid)).json()
    expect(detail.session.status).toBe('completed')
    expect(detail.session.distance_m).toBe(final.length_m)
    expect(detail.session.settings).toEqual(prepared.settings)
    expect(detail.preview.some((sample: { gear: number }) => sample.gear === 11)).toBe(true)
    expect(errors).toEqual([])
    await testInfo.attach('rr-13-synthetic-ride.csv', { body: csv, contentType: 'text/csv' })
    await testInfo.attach('rr-13-result.json', { body: Buffer.from(JSON.stringify({ final, detail }, null, 2)), contentType: 'application/json' })
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
    if (routeId) await request.delete('/api/v1/routes/' + routeId)
  }
})
