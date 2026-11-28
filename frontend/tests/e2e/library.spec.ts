import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'

test('saves explicitly, restores from library, trains with comparison and safely deletes', async ({ page, request }) => {
  let routeId: string | undefined
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    await page.getByRole('button', { name: 'Datei einlesen' }).click()
    const save = page.getByRole('button', { name: 'In Bibliothek speichern' })
    await expect(save).toBeEnabled()
    expect((await (await request.get('/api/v1/routes')).json()).routes).toHaveLength(0)
    await save.click()
    await expect(page.getByText('Strecke in der Bibliothek gespeichert.', { exact: true })).toBeVisible()
    const rows = (await (await request.get('/api/v1/routes')).json()).routes
    expect(rows).toHaveLength(1)
    routeId = rows[0].id
    await page.reload()
    await openImport(page)
    const library = page.getByRole('region', { name: 'Streckenbibliothek' })
    await library.getByRole('button', { name: /^Strecke auswählen:/ }).click()
    await expect(library.getByRole('heading', { name: /^Ausgewählt:/ })).toBeVisible()
    expect(await page.getByLabel('GPX-/FIT-Datei auswählen').inputValue()).toBe('')
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await prepareInWindow(page)
    const start = training.getByRole('button', { name: 'Training starten' })
    await expect(start).toBeEnabled()
    await openImport(page)
    await expect(library.getByRole('button', { name: /^Strecke löschen:/ })).toBeDisabled()
    await page.getByRole('button', { name: 'Strecke importieren und einlesen schließen', exact: true }).click()
    const state = await (await request.get('/api/v1/sessions/current')).json()
    expect(state.route_id).toBe(routeId)
    expect(state.original.status).toBe('available')
    await start.click()
    await expect(training.locator('.original-profile-marker')).toBeVisible()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(0)
    expect((await request.delete('/api/v1/routes/' + routeId)).status()).toBe(409)
    await stopTraining(page)
    await openImport(page)
    const remove = library.getByRole('button', { name: /^Strecke löschen:/ })
    await expect(remove).toBeEnabled()
    await remove.click()
    await library.getByRole('button', { name: 'Abbrechen' }).click()
    expect((await request.get('/api/v1/routes/' + routeId)).status()).toBe(200)
    await remove.click()
    await library.getByRole('button', { name: 'Endgültig löschen' }).click()
    await expect(library.getByText(/Noch keine Strecken gespeichert/)).toBeVisible()
    expect((await request.get('/api/v1/routes/' + routeId)).status()).toBe(404)
    expect(errors).toEqual([])
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
    if (routeId) await request.delete('/api/v1/routes/' + routeId)
  }
})
