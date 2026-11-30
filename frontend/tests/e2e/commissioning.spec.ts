import { expect, test } from './fixtures'
import path from 'node:path'
import { openImport } from './uiHelpers'

test('guided fake commissioning is passive until consent and stops without releasing route control', async ({ page, request }) => {
  await page.setViewportSize({ width: 1920, height: 1080 })
  try {
    await page.goto('/')
    const dialog = await openImport(page)
    await dialog.getByRole('button', { name: 'Bluetooth-Testtrainer suchen', exact: true }).click()
    await dialog.getByLabel('Trainer für die nächste Fahrt').selectOption({ label: 'Bluetooth-Testtrainer (simuliert)' })
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    await page.getByRole('button', { name: 'Datei einlesen', exact: true }).click()
    await dialog.getByRole('button', { name: 'Training vorbereiten', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await page.getByRole('button', { name: 'Trainer-Ersttest', exact: true }).click()
    const trial = page.getByRole('dialog', { name: 'Trainer-Ersttest', exact: true })
    await expect(trial.getByText('Simulierter Bluetooth-Testtrainer', { exact: true })).toBeVisible()
    const start = trial.getByRole('button', { name: 'Leistungstest starten', exact: true })
    await expect(start).toBeDisabled()
    const session = await (await request.get('/api/v1/sessions/current')).json()
    const url = '/api/v1/trainers/test/' + session.id
    await expect.poll(async () => (await (await request.get(url)).json()).can_start).toBe(true)
    expect((await (await request.get(url)).json()).status).toBe('idle')
    await trial.getByRole('checkbox').check()
    await expect(start).toBeEnabled()
    await start.click()
    await expect(trial.getByText(/Begrenzter Leistungstest läuft/)).toBeVisible()
    await expect(trial.getByRole('button', { name: 'Trainer-Ersttest schließen' })).toBeDisabled()
    const active = await (await request.get(url)).json()
    expect(active.target_power_w).toBeLessThanOrEqual(20)
    expect(active.hardware_validated).toBe(false)
    expect((await request.post('/api/v1/sessions/' + session.id + '/actions', { data: { action: 'start' } })).status()).toBe(409)
    await page.screenshot({ path: 'test-results/trainer-first-ride.png' })
    await trial.getByRole('button', { name: 'Leistungstest sofort beenden', exact: true }).click()
    await expect(trial.getByText(/Stop vom Trainer bestätigt/)).toBeVisible()
    expect((await (await request.get(url)).json()).status).toBe('finished')
    expect((await (await request.get('/api/v1/sessions/current')).json()).state).toBe('finished')
    for (const width of [768,390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      expect(await trial.evaluate(n => n.scrollWidth <= n.clientWidth)).toBe(true)
    }
    await trial.getByRole('button', { name: 'Trainer-Ersttest schließen' }).click()
    await page.reload()
    await page.getByRole('button', { name: 'Trainer-Ersttest', exact: true }).click()
    await expect(trial.getByText(/Stop vom Trainer bestätigt/)).toBeVisible()
    await expect(trial.getByRole('button', { name: 'Leistungstest starten', exact: true })).toBeDisabled()
  } finally {
    const session = await (await request.get('/api/v1/sessions/current')).json()
    if (session && ['ready','running','paused'].includes(session.state))
      await request.post('/api/v1/sessions/' + session.id + '/actions', { data: { action: 'stop' } })
  }
})
