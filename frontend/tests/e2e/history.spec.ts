import { openImport, openSettings, closeSettings, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test } from './fixtures'
import path from 'node:path'
import { readFile } from 'node:fs/promises'

test('finished mock ride persists across reload with details, gap-aware charts and CSV download', async ({ page, request }) => {
  let sid: string | undefined
  try {
    await page.goto('/')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    await page.getByRole('button', { name: 'Datei einlesen' }).click()
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await prepareInWindow(page)
    await expect(training.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    await openSettings(page)
    await page.getByRole('dialog').getByLabel('Lastmodus dieser Einheit').selectOption('mock_gear')
    await closeSettings(page)
    await training.getByRole('button', { name: 'Training starten' }).click()
    sid = (await (await request.get('/api/v1/sessions/current')).json()).id
    await expect.poll(async () => (await (await request.get('/api/v1/history/' + sid)).json()).session?.distance_m).toBeGreaterThan(0)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    const paused = await (await request.get('/api/v1/sessions/current')).json()
    await page.waitForTimeout(1200)
    await training.getByRole('button', { name: 'Fortsetzen' }).click()
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(paused.distance_m)
    await stopTraining(page)
    await expect.poll(async () => (await (await request.get('/api/v1/history/' + sid)).json()).session?.status).toBe('stopped')
    await page.reload()
    await openSettings(page)
    await page.getByText('Trainingshistorie und CSV', { exact: true }).click()
    const history = page.getByRole('region', { name: 'Trainingshistorie', exact: true })
    await history.getByRole('button', { name: /Details zu/ }).first().click()
    await expect(history.getByRole('img', { name: 'Leistungsverlauf über aktive Trainingszeit' })).toBeVisible()
    await expect(history.getByText(/Lastmodus: Gangabhängige Mocklast/)).toBeVisible()
    const downloadEvent = page.waitForEvent('download')
    await history.getByRole('link', { name: 'CSV herunterladen' }).click()
    const download = await downloadEvent
    expect(download.suggestedFilename()).toBe('routeride-' + sid + '.csv')
    const csv = await readFile((await download.path())!, 'utf8')
    expect(csv).toContain('recorded_at')
    expect(csv).toContain('cadence_rpm')
    expect(csv).toContain('mock_gear')
    expect(csv).toContain('paused')
    expect(csv).toContain(sid)
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
  }
})
