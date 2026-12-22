import { openImport } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'

// #216, ADR 0052: a loaded route ridden without trainer in time lapse; nothing is recorded.
test.afterEach(async ({ request }) => {
  const state = await (await request.get('/api/v1/sessions/current')).json()
  if (state && ['ready', 'running', 'paused'].includes(state.state)) {
    await request.post('/api/v1/sessions/' + state.id + '/actions', { data: { action: 'stop' } })
  }
})

test('simulation rides the loaded GPX in time lapse to the finish without trainer or recording (#216)', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.setViewportSize({ width: 1366, height: 768 })
  const historyBefore = (await (await request.get('/api/v1/history')).json()).sessions.length
  const routesBefore = (await (await request.get('/api/v1/routes')).json()).routes.length
  await page.goto('/')
  const dialog = await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
  await expect(dialog.getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
  await page.getByRole('button', { name: 'Zurück zum Training' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)

  await page.getByRole('checkbox', { name: 'Simulation ohne Trainer' }).check()
  await page.getByRole('combobox', { name: 'Zeitraffer' }).selectOption('10')
  await page.getByRole('button', { name: 'Simulation starten' }).click()
  const status = page.getByRole('list', { name: 'Sitzungsstatus' })
  await expect(status).toContainText('Training läuft')
  await expect(page.getByRole('list', { name: 'Trainerverbindung' })).toContainText('Simulation ohne Trainer · 10×')
  const state = await (await request.get('/api/v1/sessions/current')).json()
  expect([state.simulation_speed, state.trainer_type, state.recording_status]).toEqual([10, 'mock', 'disabled'])
  await page.screenshot({ path: 'test-results/simulation-running.png' })

  // Time lapse: virtual time runs clearly faster than the wall clock.
  const t0 = Date.now(), e0 = state.elapsed_s
  await page.waitForTimeout(1000)
  const later = await (await request.get('/api/v1/sessions/current')).json()
  expect(later.elapsed_s - e0).toBeGreaterThan(3 * (Date.now() - t0) / 1000)

  await page.getByRole('combobox', { name: 'Zeitraffer' }).selectOption('2')
  await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).simulation_speed).toBe(2)
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(status).toContainText('Pausiert')
  await page.getByRole('combobox', { name: 'Zeitraffer' }).selectOption('10')
  await page.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
  await expect(status).toContainText('Beendet', { timeout: 30_000 })
  await expect(page.getByText('Streckenziel erreicht.', { exact: true })).toBeVisible()
  // Not recorded: no summary dialog, no history entry, no library entry, nothing to continue.
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect((await (await request.get('/api/v1/history')).json()).sessions).toHaveLength(historyBefore)
  expect((await (await request.get('/api/v1/routes')).json()).routes).toHaveLength(routesBefore)
  await expect(page.getByRole('button', { name: 'Simulation starten' })).toBeEnabled()
  expect(errors).toEqual([])
})

test('a simulation shows place-name signs and shifts with the automatic gearbox (#216)', async ({ page, request }) => {
  test.setTimeout(60_000)
  // The 400 m control route runs east along 52° N; the hamlet's edge lies about 100 m in.
  await page.route('**/api/v1/places?**', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ elements: [
    { type: 'node', id: 1, lat: 52.0, lon: 13.0 + 350 / 68_459, tags: { place: 'hamlet', name: 'Musterweiler' } },
    { type: 'area', id: 2, tags: { 'ISO3166-1': 'DE' } }] }) }))
  await page.setViewportSize({ width: 1920, height: 1080 })
  await page.goto('/')
  const dialog = await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/routeride-control-test.gpx'))
  await expect(dialog.getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
  await page.getByRole('button', { name: 'Zurück zum Training' }).click()
  await page.getByRole('checkbox', { name: 'Simulation ohne Trainer' }).check()
  await page.getByRole('combobox', { name: 'Zeitraffer' }).selectOption('10')
  await page.getByRole('button', { name: 'Simulation starten' }).click()
  // Only then the backend holds the new simulation, not the finished ride of an earlier test.
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Training läuft')
  const gears = new Set<number>(), cadences = new Set<number>()
  const sign = page.getByRole('region', { name: 'Live-Streckenkarte' }).getByRole('status', { name: 'Ortseinfahrt: Musterweiler' })
  let signSeen = false
  for (let i = 0; i < 40; i++) {
    const state = await (await request.get('/api/v1/sessions/current')).json()
    expect([state.length_m > 390, state.gear.load_strategy]).toEqual([true, 'mock_gear'])
    if (state.state === 'running') { gears.add(state.gear.number); if (state.cadence_rpm !== null) cadences.add(Math.round(state.cadence_rpm)) }
    signSeen ||= await sign.isVisible()
    if (state.state === 'finished') break
    await page.waitForTimeout(250)
  }
  expect(signSeen).toBe(true)
  expect(gears.size).toBeGreaterThan(1)
  expect(cadences.size).toBeGreaterThan(1)
})
