import { expect, test } from '@playwright/test'
import path from 'node:path'

test('settings persist across reload and a prepared session retains its own values', async ({ page, request }) => {
  const original = await (await request.get('/api/v1/settings')).json()
  try {
    await page.goto('/')
    const settings = page.getByRole('region', { name: 'Fahrer- und Trainingseinstellungen', exact: true })
    await settings.getByLabel(/Fahrergewicht/).fill('100')
    await settings.getByLabel(/Fahrradgewicht/).fill('15')
    await settings.getByRole('button', { name: 'Einstellungen speichern' }).click()
    await expect(settings.getByRole('status')).toBeVisible()
    await page.reload()
    await expect(settings.getByLabel(/Fahrergewicht/)).toHaveValue('100')
    await page.getByLabel('GPX-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    await page.getByRole('button', { name: 'GPX einlesen' }).click()
    const training = page.getByRole('region', { name: 'GPX-Training mit MockTrainer' })
    await training.getByRole('button', { name: 'Mock-Training vorbereiten' }).click()
    const used = training.getByRole('region', { name: 'Verwendete Einstellungen dieser Einheit' })
    await expect(used.getByText('115 kg', { exact: true })).toBeVisible()
    await settings.getByLabel(/Fahrergewicht/).fill('80')
    await settings.getByRole('button', { name: 'Einstellungen speichern' }).click()
    await expect(settings.getByRole('status')).toBeVisible()
    await expect(used.getByText('115 kg', { exact: true })).toBeVisible()
    await training.getByRole('button', { name: 'Training beenden' }).click()
    await training.getByRole('button', { name: 'Mock-Training vorbereiten' }).click()
    await expect(used.getByText('95 kg', { exact: true })).toBeVisible()
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
    const latest = await (await request.get('/api/v1/settings')).json()
    await request.put('/api/v1/settings', { data: { rider_mass_kg: original.rider_mass_kg,
      bike_mass_kg: original.bike_mass_kg, crr: original.crr, grade_factor: original.grade_factor,
      expected_revision: latest.revision } })
  }
})
