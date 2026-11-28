import { openImport, openSettings, closeSettings, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test, type Locator } from './fixtures'
import path from 'node:path'

async function value(region: Locator, label: string) {
  return region.locator('dl > div').filter({ has: region.page().locator('dt', { hasText: new RegExp('^' + label + '$') }) })
    .locator('dd').innerText()
}

test.afterEach(async ({ request }) => {
  const state = await (await request.get('/api/v1/sessions/current')).json()
  if (state && ['ready', 'running', 'paused'].includes(state.state)) {
    await request.post('/api/v1/sessions/' + state.id + '/actions', { data: { action: 'stop' } })
  }
})

test('live dashboard shows sensor values and moving profile, survives reload and pauses exactly', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
  await page.getByRole('button', { name: 'Datei einlesen' }).click()
  const region = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  await prepareInWindow(page)
  await expect(region.getByRole('button', { name: 'Training starten' })).toBeEnabled()
  await openSettings(page)
  const diagnostics = page.getByRole('region', { name: 'Technische Trainingsanzeigen' })
  await expect.poll(() => value(diagnostics, 'Leistung')).toBe('150,0 W')
  await expect.poll(() => value(diagnostics, 'Trainer-Geschwindigkeit')).toBe('18,0 km/h')
  await closeSettings(page)
  await expect(region.getByRole('img', { name: /Live-Höhenprofil/ })).toBeVisible()
  const marker = region.locator('.live-profile-marker')
  const before = await marker.getAttribute('cx')
  await region.getByRole('button', { name: 'Training starten' }).click()
  await expect(marker).not.toHaveAttribute('cx', before!)
  await region.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(region.getByText('Pausiert', { exact: true })).toBeVisible()
  const pausedState = await (await request.get('/api/v1/sessions/current')).json()
  const paused = await value(region, 'Gefahrene Distanz')
  const pausedMarker = await marker.getAttribute('cx')
  await page.waitForTimeout(1400)
  expect(await value(region, 'Gefahrene Distanz')).toBe(paused)
  await expect(marker).toHaveAttribute('cx', pausedMarker!)
  await page.reload()
  await expect(region.getByText('Pausiert', { exact: true })).toBeVisible()
  await expect(region.getByRole('img', { name: /Live-Höhenprofil/ })).toBeVisible()
  await expect(marker).toHaveAttribute('cx', pausedMarker!)
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1024 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await region.screenshot({ path: 'test-results/live-dashboard-mobile.png' })
  await region.getByRole('button', { name: 'Fortsetzen' }).click()
  await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(pausedState.distance_m)
  await stopTraining(page)
  await expect(region.getByText('Beendet', { exact: true })).toBeVisible()
  expect(errors).toEqual([])
})

test('silent live transport is marked stale; reconnect updates display without resuming', async ({ page, request }) => {
  // Prepare through the real API. Only the WS delivery is intercepted, not training.
  const fs = await import('node:fs/promises')
  const create = await request.post('/api/v1/sessions?track_index=0&segment_index=0', {
    data: await fs.readFile(path.resolve('../fixtures/gpx/synthetic-training.gpx')),
    headers: { 'content-type': 'application/gpx+xml' },
  })
  const created = await create.json()
  expect(create.status()).toBe(201)
  await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).telemetry_ready).toBe(true)
  await request.post('/api/v1/sessions/' + created.id + '/actions', { data: { action: 'start' } })
  let blocked = true
  await page.routeWebSocket('**/api/v1/live', ws => {
    if (!blocked) ws.connectToServer()
    // Silent accepted connection triggers the client's watchdog.
  })
  await page.goto('/')
  const region = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  await expect(region.getByText('Training läuft', { exact: true })).toBeVisible()
  await expect(region.getByText('Daten nicht aktuell')).toBeVisible({ timeout: 8000 })
  expect(await value(region, 'Geschwindigkeit')).toBe('Unbekannt')
  await expect(region.getByRole('button', { name: 'Pause', exact: true })).toBeEnabled()
  blocked = false
  await region.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(region.getByText('Pausiert', { exact: true })).toBeVisible()
  await page.waitForTimeout(1400)
  const state = await (await request.get('/api/v1/sessions/current')).json()
  expect(state.state).toBe('paused')
  await expect(region.getByRole('button', { name: 'Fortsetzen' })).toBeEnabled()
})
