import path from 'node:path'
import { expect, test } from './fixtures'
import { openImport, stopTraining } from './uiHelpers'

const name = 'KICKR CORE 809F'
const file = path.resolve('../fixtures/gpx/synthetic-original-ride.gpx')

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/trainers', route =>
    route.fulfill({ json: { bluetooth_enabled: true, preferred_trainer: name } }))
})

test('searches with gear load by default and shows mode selection on the dashboard', async ({ page, request }) => {
  await page.route('**/api/v1/trainers/scan', async route => {
    expect(route.request().postDataJSON()).toEqual({ mode: 'ble_gear' })
    const response = await request.post('/api/v1/trainers/scan', { data: { mode: 'ble_test' } })
    expect(response.ok()).toBe(true)
    const data = await response.json()
    await route.fulfill({ json: { devices: data.devices.map((device: { id: string }) =>
      ({ id: device.id, name, kind: 'ble_gear' })) } })
  })
  const startupScan = page.waitForResponse(response => response.url().endsWith('/api/v1/trainers/scan'))
  await page.goto('/')
  expect((await startupScan).ok()).toBe(true)
  const controls = page.getByRole('region', { name: 'Trainereinstellungen', exact: true })
  await expect(controls.getByLabel('Trainereinstellung', { exact: true })).toHaveValue('ble_gear')
  await expect(controls.getByText(name + ' gefunden.', { exact: true })).toBeVisible()
  const dialog = await openImport(page)
  await expect(dialog.getByLabel('Trainereinstellung', { exact: true })).toHaveCount(0)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(file)
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Training starten', exact: true })).toBeEnabled()
  await page.screenshot({ path: 'test-results/dashboard-trainer-modes.png' })
  await stopTraining(page)
  await page.unrouteAll({ behavior: 'wait' })
})

test('keeps the selected load mode and never starts a mock ride when no KICKR is found', async ({ page }) => {
  await page.route('**/api/v1/trainers/scan', route => route.fulfill({ json: { devices: [] } }))
  await page.goto('/')
  await expect(page.getByRole('region', { name: 'Bluetooth-Trainersuche' })).toBeVisible()
  // ADR 0025: with a configured trainer the import dialog opens by itself at start.
  await expect(page.getByRole('dialog', { name: 'Strecke importieren', exact: true })).toBeVisible()
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(file)
  await page.getByRole('button', { name: 'Zurück zum Training' }).click()
  await expect(page.getByText(/KICKR CORE 809F nicht gefunden/).last()).toBeVisible()
  await expect(page.locator('[data-control="play"]')).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Training vorbereiten', exact: true })).toBeDisabled()
  await expect(page.getByText('Wird automatisch vorbereitet, sobald der Trainer gefunden ist.')).toBeVisible()
  await page.getByLabel('Trainereinstellung', { exact: true }).selectOption('manual')
  await expect(page.getByRole('button', { name: 'Mock-Training vorbereiten' })).toBeEnabled()
})

test('changing mode automatically searches again before explicit preparation', async ({ page, request }) => {
  const scans: string[] = []
  let preparations = 0
  await page.route('**/api/v1/trainers/scan', async route => {
    const mode = route.request().postDataJSON().mode
    scans.push(mode)
    const response = await request.post('/api/v1/trainers/scan', { data: { mode: 'ble_test' } })
    const data = await response.json()
    await route.fulfill({ json: { devices: data.devices.map((device: { id: string }) =>
      ({ id: device.id, name, kind: mode })) } })
  })
  await page.route('**/api/v1/sessions?*', async route => {
    preparations++
    await route.continue()
  })
  await page.goto('/')
  await expect(page.getByText(name + ' gefunden.', { exact: true })).toBeVisible()
  await page.getByLabel('Trainereinstellung', { exact: true }).selectOption('ble')
  await expect.poll(() => scans).toEqual(['ble_gear', 'ble'])
  await expect(page.getByText(name + ' gefunden.', { exact: true })).toBeVisible()
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(file)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(preparations).toBe(1)
  await expect(page.getByLabel('Trainereinstellung', { exact: true })).toBeDisabled()
  await stopTraining(page)
  await page.unrouteAll({ behavior: 'wait' })
})
