import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test, type Locator } from './fixtures'
import path from 'node:path'

async function metric(region: Locator, label: string) {
  return region.locator('dl > div').filter({
    has: region.page().locator('dt', { hasText: new RegExp('^' + label + '$') }),
  }).locator('dd').innerText()
}
async function prepare(page: import('./fixtures').Page, file: string) {
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/' + file))
  await page.getByRole('button', { name: 'Datei einlesen' }).click()
  const region = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  await prepareInWindow(page)
  await expect(region.getByRole('button', { name: 'Training starten' })).toBeEnabled()
  return region
}

test.afterEach(async ({ request }) => {
  const response = await request.get('/api/v1/sessions/current')
  const current = await response.json()
  if (current && ['ready', 'running', 'paused'].includes(current.state)) {
    await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
  }
})

test('runs, pauses without progress, resumes and restores controls after reload', async ({ page, request }) => {
  const region = await prepare(page, 'synthetic-training.gpx')
  await page.setViewportSize({ width: 768, height: 1024 })
  await region.getByRole('button', { name: 'Training starten' }).click()
  await expect(region.getByText('Training läuft', { exact: true })).toBeVisible()
  await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(0)
  await region.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(region.getByText('Pausiert', { exact: true })).toBeVisible()
  const paused = await (await request.get('/api/v1/sessions/current')).json()
  const distance = await metric(region, 'Gefahrene Distanz')
  const elapsed = await metric(region, 'Trainingszeit')
  await page.waitForTimeout(1500)
  expect(await metric(region, 'Gefahrene Distanz')).toBe(distance)
  expect(await metric(region, 'Trainingszeit')).toBe(elapsed)
  await region.getByRole('button', { name: 'Fortsetzen' }).click()
  await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(paused.distance_m)
  await page.reload()
  await expect(region.getByText('Training läuft', { exact: true })).toBeVisible()
  await stopTraining(page)
  await expect(region.getByText('Beendet', { exact: true })).toBeVisible()
})

test('finishes exactly at the target without further progress', async ({ page, request }) => {
  const region = await prepare(page, 'synthetic-training-short.gpx')
  await region.getByRole('button', { name: 'Training starten' }).click()
  await expect(region.getByText('Streckenziel erreicht.', { exact: true })).toBeVisible()
  await expect(region.getByRole('button', { name: 'Training starten' })).toBeDisabled()
  const final = await (await request.get('/api/v1/sessions/current')).json()
  expect(final.distance_m).toBe(final.length_m)
  expect(final.remaining_m).toBe(0)
  expect(final.stop_confirmed).toBe(true)
  expect(final.speed_mps).toBe(0)
  await page.waitForTimeout(1200)
  const later = await (await request.get('/api/v1/sessions/current')).json()
  expect(later.distance_m).toBe(final.distance_m)
  expect(later.elapsed_s).toBe(final.elapsed_s)
})
