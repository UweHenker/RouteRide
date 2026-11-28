import { openImport, openSettings, closeSettings, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'

test('tablet gear UI configures bounds, shifts, restores after reload and blocks pause changes', async ({ page, request }) => {
  await page.setViewportSize({ width: 768, height: 1024 })
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    await page.getByRole('button', { name: 'Datei einlesen' }).click()
    const region = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await prepareInWindow(page)
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 12 / 24')
    const before = await (await request.get('/api/v1/sessions/current')).json()
    const profile = await (await request.get('/api/v1/sessions/' + before.id + '/profile')).json()
    await openSettings(page)
    await page.getByText('24 Gänge konfigurieren (vor Trainingsstart)', { exact: true }).click()
    await page.getByRole('dialog').getByLabel(/24 Übersetzungen:/).fill(Array.from({ length: 24 }, (_, i) => (i + 1) / 10).join(' '))
    await page.getByRole('dialog').getByLabel('Startgang', { exact: true }).fill('24')
    await page.getByRole('dialog').getByRole('button', { name: 'Getriebe übernehmen' }).click()
    await closeSettings(page)
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 24 / 24')
    await expect(region.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
    await region.getByRole('button', { name: 'Einen Gang herunterschalten' }).click()
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 23 / 24')
    await page.reload()
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 23 / 24')
    await region.getByRole('button', { name: 'Training starten' }).click()
    await region.getByRole('button', { name: 'Einen Gang herunterschalten' }).click()
    await expect(region.getByLabel('Aktueller Gang')).toHaveText('Gang 22 / 24')
    await region.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(region.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
    await expect(region.getByRole('button', { name: 'Einen Gang herunterschalten' })).toBeDisabled()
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
