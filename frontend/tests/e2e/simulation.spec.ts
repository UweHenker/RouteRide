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
  // Not recorded: no summary dialog, no history entry. At the finish there is nothing to continue (#227).
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect((await (await request.get('/api/v1/history')).json()).sessions).toHaveLength(historyBefore)
  expect(await (await request.get('/api/v1/history/resume')).json()).toBeNull()
  await expect(page.getByRole('button', { name: 'Letzte Fahrt fortsetzen' })).toHaveCount(0)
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

test('"Letzte Fahrt fortsetzen" continues where a stopped simulation ended (#227)', async ({ page, request }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1366, height: 768 })
  await page.goto('/')
  const dialog = await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/routeride-control-test.gpx'))
  await expect(dialog.getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
  await page.getByRole('button', { name: 'Zurück zum Training' }).click()
  await page.getByRole('checkbox', { name: 'Simulation ohne Trainer' }).check()
  await page.getByRole('combobox', { name: 'Zeitraffer' }).selectOption('5')
  await page.getByRole('button', { name: 'Simulation starten' }).click()
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Training läuft')
  // The virtual rider covers 120 m in a few seconds at 5×; a slow CI runner needs longer, so wait up to 20 s.
  await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m, { timeout: 20_000 }).toBeGreaterThan(120)
  await page.getByRole('button', { name: 'Training beenden', exact: true }).click()
  await page.getByRole('dialog', { name: 'Training beenden?' }).getByRole('button', { name: 'Training endgültig beenden' }).click()
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Beendet')
  const ended = (await (await request.get('/api/v1/sessions/current')).json()).distance_m
  const resume = await (await request.get('/api/v1/history/resume')).json()
  expect(resume.position_m).toBeCloseTo(ended, 0)
  const button = page.getByRole('button', { name: 'Letzte Fahrt fortsetzen' })
  await expect(button).toBeEnabled()
  await expect(button).toHaveAttribute('title', new RegExp(`ab km ${(ended / 1000).toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} weiterfahren`))
  await button.click()
  await expect(page.getByText(/Fortsetzung der letzten Fahrt ab km/)).toBeVisible()
})
