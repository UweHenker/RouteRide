import { expect, test } from './fixtures'
import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import path from 'node:path'

test('manual mock values drive a real ride, coast, survive paused reload and enter exports', async ({ page, request }, info) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1920, height: 1080 })
  const current = async () => (await (await request.get('/api/v1/sessions/current')).json())
  const openMock = async () => {
    await page.getByRole('button', { name: 'Mock-Trainer', exact: true }).click()
    return page.getByRole('dialog', { name: 'Mock-Trainer', exact: true })
  }
  const closeMock = async () => {
    await page.getByRole('button', { name: 'Mock-Trainer schließen', exact: true }).click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  }
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-mock-inputs.gpx'))
    await page.getByRole('button', { name: 'Datei einlesen', exact: true }).click()
    await prepareInWindow(page)
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    const sid: string = (await current()).id
    await openMock()
    await page.getByRole('button', { name: 'Ausrollen · 0 W' }).click()
    await expect.poll(async () => (await current()).power_w).toBe(0)
    await closeMock()
    await training.getByRole('button', { name: 'Training starten' }).click()
    await expect.poll(async () => (await current()).original.distance_m).toBeGreaterThan(5)
    expect((await current()).distance_m).toBe(0)
    await expect(training.locator('.comparison-label')).toHaveText('Rückstand')
    await openMock()
    await page.getByRole('button', { name: 'Schneller · 300 W' }).click()
    await expect.poll(async () => (await current()).power_w).toBe(300)
    await closeMock()
    await expect.poll(async () => {
      const s = await current(); return s.distance_m - s.original.distance_m
    }, { timeout: 20_000 }).toBeGreaterThan(0)
    await expect(training.locator('.comparison-label')).toHaveText('Vorsprung')
    await expect(training.getByRole('img', { name: 'Du gewinnst gegenüber der Originalfahrt' })).toBeVisible()
    for (const label of ['Gefahrene Distanz', 'Restdistanz', 'Gefahrene Distanz der Originalfahrt']) {
      const metric = training.locator('.main-metrics > div').filter({ has: page.locator('dt', { hasText: new RegExp('^' + label + '$') }) })
      await expect(metric.locator('dd')).toHaveText(/^\d+,\d km$/)
    }
    await expect(training.locator('.main-metrics > div').filter({ has: page.getByText('Abstand zur Originalfahrt', { exact: true }) })).toContainText(/[+−]?\d+,\d{2} km/)
    await openMock()
    await page.getByRole('button', { name: 'Ausrollen · 0 W' }).click()
    await expect.poll(async () => (await current()).power_w).toBe(0)
    const coast = await current()
    await closeMock()
    await expect.poll(async () => (await current()).elapsed_s).toBeGreaterThan(coast.elapsed_s)
    const coastLater = await current()
    expect(coastLater.state).toBe('running')
    expect(coastLater.speed_mps).toBeLessThan(coast.speed_mps)
    expect(coastLater.distance_m).toBeGreaterThanOrEqual(coast.distance_m)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
    const paused = await current()
    const dialog = await openMock()
    await dialog.getByLabel('Mock-Leistung (W)').fill('80')
    await dialog.getByLabel('Mock-Kadenz (U/min)').fill('60')
    await dialog.getByRole('button', { name: 'Mock-Werte übernehmen' }).click()
    await expect.poll(async () => (await current()).power_w).toBe(80)
    expect((await current()).state).toBe('paused')
    expect((await current()).distance_m).toBe(paused.distance_m)
    expect((await current()).elapsed_s).toBe(paused.elapsed_s)
    await page.screenshot({ path: 'test-results/mock-trainer-controls.png' })
    await page.reload()
    await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
    const restored = await openMock()
    await expect(restored.getByLabel('Mock-Leistung (W)')).toHaveValue('80')
    await expect(restored.getByLabel('Mock-Kadenz (U/min)')).toHaveValue('60')
    await closeMock()
    await training.getByRole('button', { name: 'Fortsetzen' }).click()
    await expect.poll(async () => (await current()).distance_m).toBeGreaterThan(paused.distance_m)
    await stopTraining(page)
    await expect.poll(async () => (await (await request.get('/api/v1/history/' + sid)).json()).session.status).toBe('stopped')
    const csv = await request.get('/api/v1/history/' + sid + '/csv')
    const text = await csv.text()
    expect(text).toContain(',300.0,100.0,')
    expect(text).toContain(',80.0,60.0,')
    const fit = await request.get('/api/v1/history/' + sid + '/fit')
    expect(fit.status()).toBe(200)
    await info.attach('manual-mock.fit', { body: await fit.body(), contentType: 'application/vnd.ant.fit' })
  } finally {
    const s = await current()
    if (s && ['ready', 'running', 'paused'].includes(s.state)) {
      await request.post('/api/v1/sessions/' + s.id + '/actions', { data: { action: 'stop' } })
    }
  }
})
