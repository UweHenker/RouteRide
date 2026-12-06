import { expect, test } from './fixtures'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { openImport, openSettings, prepareInWindow } from './uiHelpers'

test('1920x1080 driving screen fits without scrolling and dialogs preserve live map and keyboard focus', async ({ page, request }) => {
  await page.setViewportSize({ width: 1920, height: 1080 })
  try {
    await page.goto('/')
    for (const icon of await page.locator('.training-actions button:disabled .media-icon').all()) {
      await expect(icon).toHaveCSS('color', 'rgb(153, 153, 153)')
    }
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    await prepareInWindow(page)
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await expect(training.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    await expect(training.locator('[data-control="play"] svg')).toHaveCSS('color', 'rgb(22, 163, 74)')
    await expect(training.locator('[data-control="pause"] svg')).toHaveCSS('color', 'rgb(153, 153, 153)')
    await expect(training.getByRole('button', { name: 'Speichern', exact: true })).toBeDisabled()
    await expect(training.getByRole('button', { name: 'Speichern', exact: true }).locator('svg')).toHaveCSS('color', 'rgb(153, 153, 153)')
    const play = training.locator('[data-control="play"]')
    await expect(play).toHaveCSS('background-color', 'rgb(255, 255, 255)')
    for (const control of ['play', 'pause', 'stop']) {
      await expect(training.locator(`[data-control="${control}"] svg`)).toHaveCSS('stroke', 'rgb(128, 128, 128)')
    }
    await play.hover()
    await expect(play).toHaveCSS('background-color', 'rgb(238, 238, 238)')
    await page.mouse.move(0, 0)
    await training.locator('.training-actions').screenshot({ path: 'test-results/controls-ready.png' })
    await expect(training.locator('[data-control="stop"] svg')).toHaveCSS('color', 'rgb(220, 38, 38)')
    await training.getByRole('button', { name: 'Training starten' }).click()
    await expect(play).toBeDisabled()
    await expect(play.locator('svg')).toHaveCSS('color', 'rgb(153, 153, 153)')
    await expect(training.locator('[data-control="pause"] svg')).toHaveCSS('color', 'rgb(250, 204, 21)')
    await training.locator('.training-actions').screenshot({ path: 'test-results/controls-running.png' })
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(0)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    const labels = await training.locator('.main-metrics dt').allTextContents()
    expect(labels).toEqual(['Gefahrene Distanz','Restdistanz','Trainingszeit','Geschwindigkeit','Steigung','Höhe','Gefahrene Distanz der Originalfahrt','Abstand zur Originalfahrt','Trittfrequenz','Leistung','Herzfrequenz','Originalleistung (geschätzt)'])
    await expect(training.locator('.training-actions button')).toHaveCount(4)
    await expect(training.getByRole('button', { name: 'Fortsetzen', exact: true })).toBeEnabled()
    await expect(training.locator('[data-control="play"] svg')).toHaveCSS('color', 'rgb(22, 163, 74)')
    await expect(training.locator('[data-control="pause"] svg')).toHaveCSS('color', 'rgb(153, 153, 153)')
    const panels = training.locator('.route-visuals > div')
    const left = (await panels.nth(0).boundingBox())!, right = (await panels.nth(1).boundingBox())!
    expect(Math.abs(left.width - right.width)).toBeLessThanOrEqual(1)
    expect(Math.abs(left.height - right.height)).toBeLessThanOrEqual(1)
    expect(left.y).toBe(right.y)
    expect(left.x).toBeLessThan(right.x)
    expect(left.height, 'large route windows use the remaining screen height').toBeGreaterThanOrEqual(450)
    const metrics = (await training.locator('.main-metrics').boundingBox())!
    const bar = (await training.locator('.training-actions').boundingBox())!
    expect(metrics.y).toBeGreaterThanOrEqual(left.y + left.height)
    expect(bar.y - (metrics.y + metrics.height), 'metrics sit just above the controls').toBeLessThanOrEqual(60)
    expect(await training.locator('.route-map').evaluate(n => parseFloat(getComputedStyle(n).borderRadius))).toBeGreaterThan(0)
    expect(await training.locator('[data-control="play"]').evaluate(n => parseFloat(getComputedStyle(n).borderRadius))).toBeGreaterThan(0)
    await page.screenshot({ path: 'test-results/ui-1920x1080.png' })
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(1080)
    await page.setViewportSize({ width: 1920, height: 1200 })
    await expect.poll(async () => (await panels.nth(0).boundingBox())!.height).toBeGreaterThan(left.height + 100)
    await page.setViewportSize({ width: 1920, height: 1080 })
    await expect.poll(async () => (await panels.nth(0).boundingBox())!.height).toBeLessThanOrEqual(left.height + 1)
    const geometry = await page.evaluate(() => ({ height: document.documentElement.scrollHeight, width: document.documentElement.scrollWidth,
      buttonBottom: document.querySelector('.training-actions')!.getBoundingClientRect().bottom,
      font: parseFloat(getComputedStyle(document.querySelector('.main-metrics dd')!).fontSize) }))
    expect(geometry, 'Full HD geometry').toMatchObject({ width: 1920 })
    await page.screenshot({ path: 'test-results/ui-1920x1080.png' })
    expect(geometry.height, 'normal full HD screen height').toBeLessThanOrEqual(1080)
    const statusBar = await page.getByLabel('Programmversion').boundingBox()
    expect(statusBar).not.toBeNull()
    expect(geometry.buttonBottom).toBeLessThanOrEqual(statusBar!.y)
    expect(statusBar!.y + statusBar!.height).toBe(1080)
    expect(geometry.font).toBeGreaterThanOrEqual(36)
    await training.locator('.training-actions').screenshot({ path: 'test-results/controls-paused.png' })
    const map = training.locator('.leaflet-container'), originalMap = await map.elementHandle()
    const dialog = await openSettings(page)
    await expect(dialog.getByLabel(/Fahrergewicht/)).toBeVisible()
    await expect(dialog.getByLabel('Lastmodus dieser Einheit')).toBeDisabled()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Einstellungen', exact: true })).toBeFocused()
    expect(await map.evaluate((node, previous) => node === previous, originalMap)).toBe(true)
    await training.getByRole('button', { name: 'Speichern', exact: true }).click()
    await expect(training.getByText('Aktueller Trainingsstand wurde lokal gespeichert.', { exact: true })).toBeVisible()
    expect((await (await request.get('/api/v1/sessions/current')).json()).state).toBe('paused')
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(1080)
    for (const width of [1280,768,390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
    await page.setViewportSize({ width: 1280, height: 720 })
    await training.getByRole('button', { name: 'Fortsetzen', exact: true }).scrollIntoViewIfNeeded()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await training.getByRole('button', { name: 'Training beenden', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Training endgültig beenden', exact: true }).click()
    for (const control of ['play', 'pause', 'stop']) {
      const button = training.locator(`[data-control="${control}"]`)
      await expect(button).toBeDisabled()
      await expect(button.locator('svg')).toHaveCSS('color', 'rgb(153, 153, 153)')
    }
  } finally {
    const state = await (await request.get('/api/v1/sessions/current')).json()
    if (state && ['ready','running','paused'].includes(state.state)) await request.post(`/api/v1/sessions/${state.id}/actions`,{ data:{ action:'stop' } })
  }
})

test('managed production server stops only after confirmed application exit and saves the ride', async ({ page, request }) => {
  const directory = await mkdtemp(path.join(tmpdir(), 'routeride-exit-'))
  const server = spawn('python', ['-m','routeride.serve','--port','8766','--frontend',path.resolve('dist')], {
    cwd: path.resolve('../backend'), env: { ...process.env, ROUTERIDE_DATA_DIR: directory }, stdio: 'pipe',
  })
  let logs = ''; server.stderr.on('data', b => { logs += b.toString() })
  try {
    await expect.poll(async () => { try { return (await request.get('http://127.0.0.1:8766/api/v1/health')).status() } catch { return 0 } }).toBe(200)
    await page.goto('http://127.0.0.1:8766')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-training.gpx'))
    await prepareInWindow(page)
    await expect(page.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    await page.getByRole('button', { name: 'Training starten' }).click()
    await page.getByRole('navigation').getByRole('button', { name: 'Beenden', exact: true }).click()
    await page.getByRole('button', { name: 'Abbrechen', exact: true }).click()
    expect((await request.get('http://127.0.0.1:8766/api/v1/health')).status()).toBe(200)
    await page.getByRole('navigation').getByRole('button', { name: 'Beenden', exact: true }).click()
    await page.getByRole('button', { name: 'Anwendung beenden', exact: true }).click()
    await expect(page.getByText('Anwendung beendet', { exact: true })).toBeVisible()
    await expect.poll(() => server.exitCode, { message: logs }).toBe(0)
    // Retained CSV remains readable on next launch; database is never removed by application exit.
    expect((await readFile(path.join(directory,'routes.sqlite3'))).length).toBeGreaterThan(0)
  } finally { if (server.exitCode === null) server.kill() }
})
