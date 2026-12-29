import { importFinished, openImport, prepareInWindow, stopTraining, TILE_NOTICE_MS } from './uiHelpers'
import { expect, test, type Locator } from './fixtures'
import type { WebSocketRoute } from '@playwright/test'
import path from 'node:path'
import { readFile } from 'node:fs/promises'
import type { TrainingSession } from '../../src/api/sessions'

// Distance of the live marker from its follow position: centred horizontally, at 70 % of the
// height, i.e. in the lower third (ADR 0028).
async function centerError(map: Locator) {
  const canvas = (await map.locator('.route-map-canvas').boundingBox())!
  const marker = (await map.locator('.route-map-live').boundingBox())!
  return Math.hypot(marker.x + marker.width / 2 - canvas.x - canvas.width / 2,
    marker.y + marker.height / 2 - canvas.y - canvas.height * 0.7)
}
async function routeScale(map: Locator) {
  const start = (await map.locator('.route-map-start').boundingBox())!
  const finish = (await map.locator('.route-map-finish').boundingBox())!
  return Math.hypot(start.x + start.width / 2 - finish.x - finish.width / 2,
    start.y + start.height / 2 - finish.y - finish.height / 2)
}

test.afterEach(async ({ request }) => {
  const session = await (await request.get('/api/v1/sessions/current')).json()
  if (session && ['ready', 'running', 'paused'].includes(session.state)) {
    await request.post('/api/v1/sessions/' + session.id + '/actions', { data: { action: 'stop' } })
  }
})

test('gap trend shows all four cases, equality, pause and responsive layout', async ({ page, request }) => {
  await page.setViewportSize({ width: 1920, height: 1080 })
  const created = await request.post('/api/v1/sessions?track_index=0&segment_index=0', {
    data: await readFile(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx')),
    headers: { 'content-type': 'application/gpx+xml' },
  })
  expect(created.status()).toBe(201)
  const base: TrainingSession = await created.json()
  let sequence = 0, elapsed_s = 10
  let latest: TrainingSession | undefined
  // Deterministic browser-only snapshots; no simulated or real trainer commands.
  // Like the real server, every (re)connected client receives the latest snapshot at once:
  // React StrictMode and the watchdog can replace the socket, and a frame sent to a socket
  // the page already closed would otherwise be lost (flaky "0,00 km — Gleichauf").
  const open = new Set<WebSocketRoute>()
  const deliver = (ws: WebSocketRoute) => {
    if (latest) ws.send(JSON.stringify({ version: 1, type: 'session', sequence: ++sequence, session: latest }))
  }
  const sendFrame = (session: TrainingSession) => { latest = session; open.forEach(deliver) }
  await page.routeWebSocket('**/api/v1/live', ws => {
    open.add(ws)
    ws.onClose(() => { open.delete(ws) })
    deliver(ws)
  })
  await page.goto('/')
  await expect.poll(() => open.size).toBeGreaterThan(0)
  const gap = page.locator('.main-metrics > div').filter({ has: page.getByText('Abstand zur Originalfahrt', { exact: true }) })
  const trend = gap.locator('.comparison-trend')
  const frame = (delta_m: number, state: TrainingSession['state'] = 'running'): TrainingSession => ({
    ...base, state, elapsed_s: elapsed_s++, distance_m: 40 + delta_m, remaining_m: base.length_m - 40 - delta_m,
    original: { ...base.original, distance_m: 40 },
  })
  sendFrame(frame(-20))
  await expect(gap).toContainText('−20 m')
  await expect(trend).toHaveAccessibleName('Trend noch nicht verfügbar')
  for (const [delta, direction, glyph, color, position] of [
    [-10, 'gewinnst', '↑', 'rgb(22, 163, 74)', 'Rückstand'],
    [-20, 'verlierst', '↓', 'rgb(220, 38, 38)', 'Rückstand'],
    [10, 'gewinnst', '↑', 'rgb(22, 163, 74)', 'Vorsprung'],
    [20, 'gewinnst', '↑', 'rgb(22, 163, 74)', 'Vorsprung'],
    [10, 'verlierst', '↓', 'rgb(220, 38, 38)', 'Vorsprung'],
  ] as const) {
    sendFrame(frame(delta))
    await expect(trend).toHaveAccessibleName(`Du ${direction} gegenüber der Originalfahrt`)
    await expect(trend).toHaveText(glyph)
    await expect(trend.locator('svg path')).toHaveAttribute('fill', 'currentColor')
    await expect(trend).toHaveCSS('color', color)
    await expect(gap).toContainText(position)
  }
  await page.screenshot({ path: 'test-results/ui-comparison-trend-1920x1080.png' })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1920)
  for (const width of [768, 390]) {
    await page.setViewportSize({ width, height: 900 })
    sendFrame(frame(10))
    await expect(trend).toHaveAccessibleName('Abstand unverändert')
    await expect(trend).toHaveText('→')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    const box = (await trend.boundingBox())!, field = (await gap.boundingBox())!
    expect(box.x + box.width).toBeLessThanOrEqual(field.x + field.width)
  }
  sendFrame(frame(10, 'paused'))
  await expect(page.getByText('Pausiert', { exact: true })).toBeVisible()
  await expect(trend).toHaveAccessibleName('Trend noch nicht verfügbar')
  sendFrame(frame(10))
  await expect(page.getByText('Training läuft', { exact: true })).toBeVisible()
  await expect(trend).toHaveAccessibleName('Trend noch nicht verfügbar')
  sendFrame(frame(20))
  await expect(trend).toHaveAccessibleName('Du gewinnst gegenüber der Originalfahrt')
})

test('synthetic comparison snapshots recolor existing map/profile markers with a yellow original', async ({ page, request }) => {
  const created = await request.post('/api/v1/sessions?track_index=0&segment_index=0', {
    data: await readFile(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx')),
    headers: { 'content-type': 'application/gpx+xml' },
  })
  expect(created.status()).toBe(201)
  let ratio = 0.75
  // Only the browser comparison snapshot is synthetic; no training/physics command is changed.
  await page.routeWebSocket('**/api/v1/live', ws => {
    const server = ws.connectToServer()
    server.onMessage(message => {
      const frame = JSON.parse(message.toString())
      if (frame.session) {
        frame.session.original.distance_m = frame.session.length_m / 2
        frame.session.distance_m = frame.session.length_m * ratio
        frame.session.remaining_m = frame.session.length_m - frame.session.distance_m
      }
      ws.send(JSON.stringify(frame))
    })
  })
  await page.goto('/')
  const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  const map = training.locator('.leaflet-container')
  await expect(training.locator('.route-map-live')).toHaveAttribute('fill', '#16a34a')
  const originalMap = await map.elementHandle()
  const marker = training.locator('.route-map-live')
  const originalMarker = await marker.elementHandle()
  await expect(training.locator('.original-map-diamond')).toHaveCSS('background-color', 'rgb(250, 204, 21)')
  await expect(training.locator('.original-profile-marker')).toHaveCSS('fill', 'rgb(250, 204, 21)')
  for (const [value, color, label] of [[0.25, '#dc2626', 'Rückstand'], [0.5, '#64748b', 'Gleichauf'], [0.75, '#16a34a', 'Vorsprung']] as const) {
    ratio = value
    await expect(marker).toHaveAttribute('fill', color)
    await expect(marker).toHaveAttribute('aria-label', `Training: ${label}`)
    await expect(training.locator('.live-profile-marker')).toHaveCSS('fill', color === '#16a34a' ? 'rgb(22, 163, 74)' : color === '#dc2626' ? 'rgb(220, 38, 38)' : 'rgb(100, 116, 139)')
    expect(await map.evaluate((node, previous) => node === previous, originalMap)).toBe(true)
    expect(await marker.evaluate((node, previous) => node === previous, originalMarker)).toBe(true)
  }
})

test('training map and profile move comparison markers together, freeze on pause and restore after reload', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  let tileRequests = 0
  await page.route('https://tile.openstreetmap.org/**', route => { tileRequests++; return route.abort() })
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
  const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  await prepareInWindow(page)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(training.getByRole('button', { name: 'Training starten' })).toBeEnabled()
  const map = training.getByRole('region', { name: 'Live-Streckenkarte' })
  await expect(map).toBeVisible()
  const goldMap = map.locator('.route-map-live')
  const blueMap = map.locator('.route-map-original')
  const goldProfile = training.locator('.live-profile-marker')
  const blueProfile = training.locator('.original-profile-marker')
  await expect(blueMap).toHaveCSS('opacity', '1')
  await expect(map.locator('.leaflet-control-scale-line')).toHaveText('500 m')
  await map.getByRole('button', { name: 'Vergrößern' }).click()
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  const chosenScale = await routeScale(map)
  const startBefore = (await map.locator('.route-map-start').boundingBox())!.y
  const beforeBlue = await blueMap.getAttribute('style')
  const beforeGoldProfile = await goldProfile.getAttribute('cx')
  const beforeBlueProfile = await blueProfile.getAttribute('x')
  await training.getByRole('button', { name: 'Training starten' }).click()
  await expect(blueMap).not.toHaveAttribute('style', beforeBlue!)
  await expect.poll(async () => Math.abs((await map.locator('.route-map-start').boundingBox())!.y - startBefore)).toBeGreaterThan(1)
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  expect(Math.abs(await routeScale(map) - chosenScale)).toBeLessThanOrEqual(1.5)
  await expect(goldProfile).not.toHaveAttribute('cx', beforeGoldProfile!)
  await expect(blueProfile).not.toHaveAttribute('x', beforeBlueProfile!)
  await training.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
  const pausedGold = await goldProfile.getAttribute('cx')
  const pausedBlue = await blueProfile.getAttribute('x')
  // The full-width profile (#163) scales with its measured width, so compare route positions after a reload.
  const pausedGoldDistance = await goldProfile.getAttribute('data-distance-m')
  const pausedBlueDistance = await blueProfile.getAttribute('data-distance-m')
  const pausedMapGold = await goldMap.getAttribute('d')
  const pausedMapBlue = await blueMap.getAttribute('style')
  await page.waitForTimeout(1400)
  await expect(goldProfile).toHaveAttribute('cx', pausedGold!)
  await expect(blueProfile).toHaveAttribute('x', pausedBlue!)
  await expect(goldMap).toHaveAttribute('d', pausedMapGold!)
  await expect(blueMap).toHaveAttribute('style', pausedMapBlue!)
  await page.setViewportSize({ width: 1440, height: 1000 })
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  expect(Math.abs(await routeScale(map) - chosenScale)).toBeLessThanOrEqual(1.5)
  await map.getByRole('button', { name: 'Verkleinern' }).click()
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  const reducedScale = await routeScale(map)
  expect(Math.abs(reducedScale - chosenScale / 2)).toBeLessThanOrEqual(1.5)
  await expect(map.getByRole('button', { name: 'Training zentrieren' })).toHaveCount(0)
  expect(Math.abs(await routeScale(map) - reducedScale)).toBeLessThanOrEqual(1.5)
  const canvas = (await map.locator('.route-map-canvas').boundingBox())!
  await page.mouse.move(canvas.x + canvas.width / 2, canvas.y + canvas.height / 2)
  await page.mouse.down()
  await page.mouse.move(canvas.x + canvas.width / 2 + 80, canvas.y + canvas.height / 2 + 50, { steps: 5 })
  await page.mouse.up()
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  await map.screenshot({ path: 'test-results/live-comparison-map.png' })
  await page.reload()
  await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
  await expect(goldProfile).toHaveAttribute('data-distance-m', pausedGoldDistance!)
  await expect(blueProfile).toHaveAttribute('data-distance-m', pausedBlueDistance!)
  await expect(blueMap).toHaveCSS('opacity', '1')
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  await expect(map.locator('.leaflet-control-scale-line')).toHaveText('500 m')
  // Importing another route must not replace the prepared session's live geometry.
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-map.gpx'))
  await importFinished(page)
  await page.getByRole('button', { name: 'Strecke importieren schließen', exact: true }).click()
  await expect(training.getByText('Synthetische Originalfahrt', { exact: true })).toBeVisible()
  await expect(blueProfile).toHaveAttribute('data-distance-m', pausedBlueDistance!)
  expect(tileRequests).toBeGreaterThan(0)
  await training.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
  await expect(goldProfile).not.toHaveAttribute('data-distance-m', pausedGoldDistance!)
  await expect.poll(() => centerError(map)).toBeLessThanOrEqual(1.5)
  await stopTraining(page)
  await expect(training.getByText('Beendet', { exact: true })).toBeVisible()
  const endBlue = await blueProfile.getAttribute('x')
  await page.waitForTimeout(1200)
  await expect(blueProfile).toHaveAttribute('x', endBlue!)
  expect(errors).toEqual([])
})

test('GPX without timestamps still trains, explicitly explains the missing blue reference and works without tiles', async ({ page }) => {
  test.setTimeout(60_000)
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
  const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  await prepareInWindow(page)
  await expect(training.getByText(/GPX-Zeitstempel fehlen/)).toBeVisible()
  await expect(training.locator('.original-profile-marker')).toHaveCount(0)
  const map = training.getByRole('region', { name: 'Live-Streckenkarte' })
  await expect(map.locator('.route-map-original')).toHaveCSS('opacity', '0')
  // #164: the notice appears only after the tile retries (2 + 5 + 15 s).
  await expect(map.getByRole('alert')).toContainText('Streckenlinie und Höhenprofil bleiben verfügbar', { timeout: TILE_NOTICE_MS })
  await training.getByRole('button', { name: 'Training starten' }).click()
  await expect(training.getByText('Training läuft', { exact: true })).toBeVisible()
  await expect(map.getByRole('button', { name: 'OpenStreetMap laden' })).toHaveCount(0)
  await page.setViewportSize({ width: 768, height: 1024 })
  await training.locator('.training-profile').screenshot({ path: 'test-results/live-comparison-profile.png' })
})
