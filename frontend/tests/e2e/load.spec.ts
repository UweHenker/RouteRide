import { openImport, openSettings, closeSettings, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'

test('explicit mock gear load responds to gears, stays bounded and stops on pause', async ({ page, request }) => {
  await page.setViewportSize({ width: 768, height: 1024 })
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await prepareInWindow(page)
    await openSettings(page)
    const mode = page.getByRole('dialog').getByLabel('Lastmodus dieser Einheit')
    await expect(mode).toHaveValue('simulation')
    await mode.selectOption('mock_gear')
    await expect(mode).toHaveValue('mock_gear')
    await closeSettings(page)
    await training.getByRole('button', { name: 'Training starten' }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).load.applied_torque_nm).toBeGreaterThan(0)
    await training.getByRole('button', { name: 'Einen Gang hochschalten' }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).load.command_gear).toBe(13)
    const active = await (await request.get('/api/v1/sessions/current')).json()
    expect(active.load.applied_torque_nm).toBeLessThanOrEqual(25)
    expect(active.load.target_power_w).toBeLessThanOrEqual(300)
    expect(active.load.hardware_validated).toBe(false)
    expect(active.applied_grade_pct).toBe(null)
    await openSettings(page)
    await expect(mode).toBeDisabled()
    await closeSettings(page)
    await page.reload()
    await openSettings(page)
    await expect(mode).toHaveValue('mock_gear')
    await closeSettings(page)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    await openSettings(page)
    await expect(page.getByRole('dialog').getByRole('region', { name: 'Laststrategie', exact: true }).getByText('0 Nm', { exact: true })).toBeVisible()
    const paused = await (await request.get('/api/v1/sessions/current')).json()
    expect(paused.load.applied_torque_nm).toBe(0)
    await page.waitForTimeout(1200)
    const later = await (await request.get('/api/v1/sessions/current')).json()
    expect(later.distance_m).toBe(paused.distance_m)
    expect(later.state).toBe('paused')
    await closeSettings(page)
    await training.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
    await expect(training.getByLabel('Aktueller Gang')).toHaveText(/^(Manuell · )?Gang 13 \/ 24$/)
    await stopTraining(page)
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
  }
})
