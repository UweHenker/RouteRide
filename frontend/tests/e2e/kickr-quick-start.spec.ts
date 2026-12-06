import path from 'node:path'
import { expect, test } from './fixtures'
import { openImport, stopTraining } from './uiHelpers'

const name = 'KICKR CORE 809F'
const file = path.resolve('../fixtures/gpx/synthetic-original-ride.gpx')

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/trainers', route =>
    route.fulfill({ json: { bluetooth_enabled: true, preferred_trainer: name } }))
})

test('finds the preferred trainer at startup and prepares on file selection', async ({ page, request }) => {
  await page.route('**/api/v1/trainers/scan', async route => {
    expect(route.request().postDataJSON()).toEqual({ mode: 'ble' })
    const response = await request.post('/api/v1/trainers/scan', { data: { mode: 'ble_test' } })
    expect(response.ok()).toBe(true)
    const data = await response.json()
    await route.fulfill({ json: { devices: data.devices.map((device: { id: string }) =>
      ({ id: device.id, name, kind: 'ble' })) } })
  })
  const startupScan = page.waitForResponse(response => response.url().endsWith('/api/v1/trainers/scan'))
  await page.goto('/')
  expect((await startupScan).ok()).toBe(true)
  await openImport(page)
  await expect(page.getByRole('dialog').getByText(name + ' gefunden.', { exact: true })).toBeVisible()
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(file)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByText(/Virtuelle Übersetzung: .* : 1 · RouteRide liest nur Messwerte/)).toBeVisible()
  const start = page.getByRole('button', { name: 'Training starten', exact: true })
  await expect(start).toBeEnabled()
  await start.click()
  await expect(page.getByText('Training läuft', { exact: true })).toBeVisible()
  await page.unroute('**/api/v1/trainers/scan')
  await stopTraining(page)
})

test('does not silently select a different trainer or start a mock ride', async ({ page }) => {
  await page.route('**/api/v1/trainers/scan', route => route.fulfill({ json: { devices: [
    { id: '00c79a48-79ed-4685-93ee-33970c100f96', name: name + ' OTHER', kind: 'ble' },
  ] } }))
  await page.goto('/')
  await expect(page.getByRole('region', { name: 'Bluetooth-Trainersuche' })).toBeVisible()
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(file)
  await expect(page.getByText('Datei erfolgreich eingelesen.')).toBeVisible()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText(/KICKR CORE 809F nicht gefunden/)).toBeVisible()
  await expect(page.locator('[data-control="play"]')).toBeDisabled()
  await dialog.getByRole('button', { name: 'Trainer oder Abschnitt manuell wählen' }).click()
  await expect(dialog.getByRole('button', { name: 'Mock-Training vorbereiten' })).toBeEnabled()
})

test('refreshes discovery after a failed preparation and keeps the imported file', async ({ page, request }) => {
  let scans = 0
  let preparations = 0
  await page.route('**/api/v1/trainers/scan', async route => {
    scans++
    expect(route.request().postDataJSON()).toEqual({ mode: 'ble' })
    const response = await request.post('/api/v1/trainers/scan', { data: { mode: 'ble_test' } })
    expect(response.ok()).toBe(true)
    const data = await response.json()
    await route.fulfill({ json: { devices: data.devices.map((device: { id: string }) =>
      ({ id: device.id, name, kind: 'ble' })) } })
  })
  await page.route('**/api/v1/sessions?*', async route => {
    preparations++
    if (preparations === 1) {
      await route.fulfill({ status: 409, json: { detail: { message: 'Trainer-Verbindung fehlgeschlagen' } } })
      return
    }
    await route.continue()
  })
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(file)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(scans).toBe(2)
  expect(preparations).toBe(2)
  await expect(page.getByRole('button', { name: 'Training starten', exact: true })).toBeEnabled()
  await expect(page.getByText('Training läuft', { exact: true })).toHaveCount(0)
  await page.unroute('**/api/v1/trainers/scan')
  await stopTraining(page)
})
