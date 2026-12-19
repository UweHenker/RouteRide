import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'

test('tablet gear display follows shifts, restores after reload and blocks pause changes (#173)', async ({ page, request }) => {
  await page.setViewportSize({ width: 768, height: 1024 })
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    const region = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await prepareInWindow(page)
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 10 / 30')
    const before = await (await request.get('/api/v1/sessions/current')).json()
    const profile = await (await request.get('/api/v1/sessions/' + before.id + '/profile')).json()
    // The gearbox is fixed in the UI; the endpoint remains a test interface.
    expect((await request.put('/api/v1/sessions/' + before.id + '/gearbox', {
      data: { ratios: Array.from({ length: 24 }, (_, i) => (i + 1) / 10), start_gear: 24 } })).ok()).toBe(true)
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 24 / 24')
    // #173: no on-screen shift buttons; the Zwift Click shifts through this endpoint.
    await expect(region.getByRole('button', { name: /Gang (hoch|herunter)schalten/ })).toHaveCount(0)
    const shift = (direction: -1 | 1) => request.post('/api/v1/sessions/' + before.id + '/gear', { data: { direction } })
    expect((await shift(1)).ok()).toBe(true) // already the highest gear: stays at 24
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 24 / 24')
    expect((await shift(-1)).ok()).toBe(true)
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 23 / 24')
    await page.reload()
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 23 / 24')
    await region.getByRole('button', { name: 'Training starten' }).click()
    expect((await shift(-1)).ok()).toBe(true)
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 22 / 24')
    await region.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(region.getByText('Pausiert', { exact: true })).toBeVisible()
    expect((await request.post('/api/v1/sessions/' + before.id + '/gear', { data: { number: 1 } })).status()).toBe(409)
    const paused = await (await request.get('/api/v1/sessions/current')).json()
    expect(paused.gear.number).toBe(22)
    expect(paused.gear.load_effective).toBe(false)
    expect(await (await request.get('/api/v1/sessions/' + before.id + '/profile')).json()).toEqual(profile)
    await stopTraining(page)
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
  }
})
