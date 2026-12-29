import { expect, test } from './fixtures'
import type { WebSocketRoute } from '@playwright/test'
import path from 'node:path'
import { readFile } from 'node:fs/promises'
import type { TrainingSession } from '../../src/api/sessions'

test.afterEach(async ({ request }) => {
  const session = await (await request.get('/api/v1/sessions/current')).json()
  if (session && ['ready', 'running', 'paused'].includes(session.state)) {
    await request.post('/api/v1/sessions/' + session.id + '/actions', { data: { action: 'stop' } })
  }
})

test('entering a village shows its yellow place-name sign left of the rider for 10 s (#194)', async ({ page, request }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1920, height: 1080 })
  const created = await request.post('/api/v1/sessions?track_index=0&segment_index=0', {
    data: await readFile(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx')),
    headers: { 'content-type': 'application/gpx+xml' },
  })
  expect(created.status()).toBe(201)
  const base: TrainingSession = await created.json()
  // The route runs 100 m north from 52.52° N; the hamlet's edge (250 m around its centre) is at ~60 m.
  const queries: string[] = []
  await page.route('**/api/v1/places?**', route => {
    queries.push(new URL(route.request().url()).search)
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ elements: [
      { type: 'node', id: 1, lat: 52.52 + 310 / 111_195, lon: 13.4, tags: { place: 'hamlet', name: 'Musterweiler' } },
      { type: 'area', id: 2, tags: { 'ISO3166-1': 'DE' } }] }) })
  })
  let sequence = 0, elapsed_s = 10
  let latest: TrainingSession | undefined
  const open = new Set<WebSocketRoute>()
  const deliver = (ws: WebSocketRoute) => {
    if (latest) ws.send(JSON.stringify({ version: 1, type: 'session', sequence: ++sequence, session: latest }))
  }
  const send = (distance_m: number) => {
    latest = { ...base, state: 'running', reason: 'running', elapsed_s: elapsed_s++, sample_age_s: 0,
      distance_m, remaining_m: base.length_m - distance_m, latitude_deg: 52.52 + distance_m / 111_195, longitude_deg: 13.4 }
    open.forEach(deliver)
  }
  await page.routeWebSocket('**/api/v1/live', ws => { open.add(ws); ws.onClose(() => { open.delete(ws) }); deliver(ws) })
  // The page reports the place data to the log in the step that makes them ready (#219); a ride past the
  // entry before that shows no sign by design ("data_late").
  const placesReady = page.waitForRequest(r => r.url().endsWith('/api/v1/places/events') && r.postDataJSON()?.event === 'data'
    && r.postDataJSON()?.kind !== 'signpost')
  await page.goto('/')
  await expect.poll(() => open.size).toBeGreaterThan(0)
  send(20)
  const map = page.getByRole('region', { name: 'Live-Streckenkarte' })
  await expect(map.locator('.route-map-live')).toBeVisible()
  await expect(page.getByText(/Ortsnamen kommen aus/)).toContainText('nicht die Streckendatei')
  await expect.poll(() => queries.length).toBe(1)
  expect(queries[0]).not.toContain('52.5209')
  await placesReady
  send(40)
  const sign = map.getByRole('status', { name: 'Ortseinfahrt: Musterweiler' })
  await expect(sign).toHaveCount(0)
  send(80)
  await expect(sign).toBeVisible()
  const shownAt = Date.now()
  await expect(sign).toHaveCSS('background-color', 'rgb(249, 209, 0)')
  await expect(sign.locator('.place-sign-frame')).toHaveCSS('border-top-color', 'rgb(17, 17, 17)')
  await expect(sign.locator('.place-sign-frame')).toHaveCSS('color', 'rgb(17, 17, 17)')
  const box = (await sign.boundingBox())!, rider = (await map.locator('.route-map-live').boundingBox())!
  expect(box.x + box.width).toBeLessThan(rider.x)
  expect(Math.abs(box.y + box.height / 2 - (rider.y + rider.height / 2))).toBeLessThan(30)
  await page.waitForTimeout(500) // fade-in finished
  await map.screenshot({ path: 'test-results/place-sign-1920x1080.png' })
  send(90)
  await expect(sign).toBeVisible()
  await expect(sign).toHaveCount(0, { timeout: 15_000 })
  const visible_ms = Date.now() - shownAt
  expect(visible_ms).toBeGreaterThan(9_000)
  expect(visible_ms).toBeLessThan(12_500)
})
