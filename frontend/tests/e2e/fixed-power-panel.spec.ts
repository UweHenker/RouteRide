import { expect, test } from './fixtures'
import { openTool } from './uiHelpers'
import fs from 'node:fs'
import path from 'node:path'

test('100-W panel requires consent, follows the phase and retains a large stop button', async ({ page, request }) => {
  const current = await (await request.get('/api/v1/sessions/current')).json()
  if (current && ['ready','running','paused'].includes(current.state))
    await request.post(`/api/v1/sessions/${current.id}/actions`, { data: { action: 'stop' } })
  const prepared = await request.post('/api/v1/sessions?track_index=0&segment_index=0', {
    data: fs.readFileSync(path.resolve('../fixtures/gpx/routeride-guided-test-1500m.gpx')),
    headers: { 'Content-Type': 'application/gpx+xml' },
  })
  expect(prepared.ok()).toBe(true)
  const sid = (await prepared.json()).id
  let running = false
  await page.route(`**/api/v1/trainers/test/${sid}`, async route => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON()
      expect(body.confirmed).toBe(true)
      running = body.action === 'start_power_steps'
    }
    await route.fulfill({ json: { session_id: sid, source: 'ble_gear', state: 'ready',
      status: running ? 'running' : 'idle', test_id: running ? sid : null,
      reason: 'testing', can_start: false, target_power_w: null,
      power_range: { min_w: 0, max_w: 2000, step_w: 1 }, capability_note: 'Simulierter Prüfstatus',
      remaining_s: running ? 59 : 0, stop_confirmed: null, power_w: running ? 99 : 50,
      cadence_rpm: 72, sample_age_s: .2, hardware_validated: false,
      fixed_mode: running, can_start_power_steps: !running, fixed_requested_w: running ? 100 : 0,
      fixed_confirmed_w: running ? 100 : null, fixed_phase: running ? 'hold_1' : 'not_started',
      fixed_elapsed_s: running ? 31 : 0, fixed_max_torque_nm: 30,
      fixed_stage: running ? 1 : null, fixed_hold_remaining_s: running ? 149 : null,
      fixed_settle_s: 10, fixed_stage_results: running ? [{ stage: 1, target_w: 100, samples: 12,
        mean_w: 99.2, min_w: 96, max_w: 102, deviation_w: -0.8, tolerance_w: 5, within_tolerance: true }] : [],
    } })
  })
  await page.setViewportSize({ width: 1920, height: 1080 })
  await page.goto('/')
  await openTool(page, 'Trainer-Ersttest')
  const panel = page.getByRole('region', { name: 'Leistungsstufentest' })
  const start = panel.getByRole('button', { name: 'Leistungsstufentest starten' })
  await expect(start).toBeDisabled()
  await panel.getByRole('checkbox').check()
  await start.click()
  await expect(panel.getByText(/Jetzt 100 W halten/)).toBeVisible()
  await expect(panel.getByText('99 W')).toBeVisible()
  await expect(panel.getByText(/Stufe 1 von 4: 100 W · noch 2:29 min/)).toBeVisible()
  await expect(panel.getByRole('table', { name: /Auswertung je Stufe/ })).toContainText('im Rahmen')
  await expect(panel.getByRole('button', { name: 'Leistungsstufentest sofort beenden' })).toBeEnabled()
  await page.screenshot({ path: 'test-results/fixed-power-test.png', fullPage: true })
  await panel.getByRole('button', { name: 'Leistungsstufentest sofort beenden' }).click()
  expect(running).toBe(false)
  await request.post(`/api/v1/sessions/${sid}/actions`, { data: { action: 'stop' } })
})
