import { expect, test } from './fixtures'
import path from 'node:path'
import { closeSettings, openImport, openSettings, openTool, stopTraining } from './uiHelpers'

test('Bluetooth test source drives a GPX ride, pauses, records its source and returns to Mock', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.setViewportSize({ width: 1920, height: 1080 })
  try {
    await page.goto('/')
    const dialog = await openImport(page)
    await dialog.getByRole('button', { name: 'Zurück zum Training' }).click()
    await page.getByRole('button', { name: 'Bluetooth-Geräte suchen', exact: true }).click()
    await expect(page.getByRole('alert')).toContainText('Bluetooth ist nicht aktiviert')
    await page.getByRole('button', { name: 'Bluetooth-Testtrainer suchen', exact: true }).click()
    await page.getByLabel('Trainer für die nächste Fahrt').selectOption({ label: 'Bluetooth-Testtrainer (simuliert)' })
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    await page.getByRole('button', { name: 'Zurück zum Training' }).click()
    await page.getByRole('button', { name: 'Training vorbereiten', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await expect(page.getByText('Bluetooth-Testtrainer (simuliert) · keine Widerstandssteuerung', { exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Training starten', exact: true })).toBeEnabled()
    const sid = (await (await request.get('/api/v1/sessions/current')).json()).id
    await page.getByRole('button', { name: 'Training starten', exact: true }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(0)
    await page.getByRole('button', { name: 'Pause', exact: true }).click()
    const paused = await (await request.get('/api/v1/sessions/current')).json()
    expect(paused.trainer_type).toBe('ble_test')
    expect(paused.stop_confirmed).toBeNull()
    expect(paused.applied_grade_pct).toBeNull()
    await page.screenshot({ path: 'test-results/ui-ble-test-1920x1080.png' })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1920)
    const settings = await openSettings(page)
    await expect(settings.getByText(/Nur Messwerte: keine Widerstandssteuerung/)).toBeVisible()
    await expect(settings.getByLabel('Lastmodus dieser Einheit')).toHaveCount(0)
    await expect(settings.getByText('150,0 W', { exact: true })).toBeVisible()
    await expect(settings.getByText('80,0 U/min', { exact: true })).toBeVisible()
    await closeSettings(page)
    const tools = await openTool(page, 'Testwerkzeuge ohne Hardware')
    await expect(tools.getByRole('button', { name: 'Trainingsverbindung unterbrechen' })).toBeDisabled()
    await tools.getByRole('button', { name: 'Testwerkzeuge ohne Hardware schließen' }).click()
    expect((await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBe(paused.distance_m)
    await page.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).elapsed_s).toBeGreaterThan(paused.elapsed_s)
    await stopTraining(page)
    await expect.poll(async () => (await (await request.get(`/api/v1/history/${sid}`)).json()).session?.trainer_type).toBe('ble_test')
    await expect.poll(async () => (await request.get(`/api/v1/history/${sid}/csv`)).status()).toBe(200)
    expect(await (await request.get(`/api/v1/history/${sid}/csv`)).text()).toContain('ble_test')
    await page.reload()
    await openImport(page)
    await expect(page.getByLabel('Trainer für die nächste Fahrt')).toHaveValue('')
    expect(errors).toEqual([])
  } finally {
    const session = await (await request.get('/api/v1/sessions/current')).json()
    if (session && ['ready', 'running', 'paused'].includes(session.state)) {
      await request.post(`/api/v1/sessions/${session.id}/actions`, { data: { action: 'stop' } })
    }
  }
})
