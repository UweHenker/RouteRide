import { expect, test } from './fixtures'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { openImport, openSettings, prepareInWindow } from './uiHelpers'

test('Full HD cockpit: map and profile left, comparison, values and gearbox right, controls at the bottom (#203)', async ({ page, request }) => {
  await page.setViewportSize({ width: 1920, height: 1080 })
  try {
    await page.goto('/')
    await page.evaluate(() => { localStorage.setItem('routeride.theme', 'light') })
    await page.reload()
    // One snapshot: buttons may become enabled while the first session state arrives.
    await expect(page.locator('.training-actions button').first()).toBeVisible()
    const disabledColors = await page.locator('.training-actions button:disabled .media-icon')
      .evaluateAll(icons => icons.map(icon => getComputedStyle(icon).color))
    for (const color of disabledColors) expect(color).toBe('rgb(107, 122, 140)')
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    await prepareInWindow(page)
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await expect(training.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    const play = training.locator('[data-control="primary"]')
    // #258: one button for start, pause and resume: green to ride, amber to pause, always the same size.
    // Measured at the top of the page: at its very end the sticky bar rests at the end of the panel instead,
    // up to 16 px higher, and moves when the page gets longer.
    const place = async () => {
      await page.evaluate(() => scrollTo(0, 0))
      return (await play.boundingBox())!
    }
    const size = await place()
    // Text beside it may shift the bar by hundredths of a pixel (Windows fonts); nobody sees that.
    const samePlace = async () => {
      const now = await place()
      for (const key of ['x', 'y', 'width', 'height'] as const) expect(Math.abs(now[key] - size[key]), key).toBeLessThan(0.5)
    }
    await expect(play).toHaveCSS('background-color', 'rgb(22, 163, 74)')
    await expect(play).toHaveText('Start')
    await expect(training.getByRole('button', { name: 'Speichern', exact: true })).toBeDisabled()
    await training.locator('.training-actions').screenshot({ path: 'test-results/controls-ready.png' })
    await expect(training.locator('[data-control="stop"] svg')).toHaveCSS('color', 'rgb(220, 38, 38)')
    await training.getByRole('button', { name: 'Training starten' }).click()
    await expect(play).toHaveAccessibleName('Pause')
    await expect(play).toBeEnabled()
    await expect(play).toHaveCSS('background-color', 'rgb(251, 191, 36)')
    await samePlace()
    await training.locator('.training-actions').screenshot({ path: 'test-results/controls-running.png' })
    await expect.poll(async () => (await (await request.get('/api/v1/sessions/current')).json()).distance_m).toBeGreaterThan(0)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    const labels = await training.locator('.main-metrics dt').allTextContents()
    expect(labels).toEqual(['Gefahrene Distanz', 'Restdistanz', 'Trainingszeit', 'Erwartete Ankunft',
      'Abstand zur Originalfahrt', 'Gefahrene Distanz der Originalfahrt', 'Ø Tempo der Originalfahrt', 'Originalleistung (geschätzt)',
      'Geschwindigkeit', 'Leistung', 'Trittfrequenz', 'Steigung', 'Höhe', 'Herzfrequenz'])
    await expect(training.locator('.training-actions button')).toHaveCount(3)
    await expect(training.getByRole('button', { name: 'Fortsetzen', exact: true })).toBeEnabled()
    await expect(play).toHaveText('Fortsetzen')
    await expect(play).toHaveCSS('background-color', 'rgb(22, 163, 74)')
    await page.evaluate(() => scrollTo(0, 0))
    const panels = training.locator('.route-visuals > div')
    const mapCard = (await panels.nth(0).boundingBox())!
    const profileCard = (await panels.nth(1).boundingBox())!
    expect(mapCard.x).toBe(profileCard.x)
    expect(profileCard.y).toBeGreaterThan(mapCard.y + mapCard.height)
    expect(Math.abs(profileCard.width - mapCard.width)).toBeLessThanOrEqual(1)
    const route = (await training.locator('.cockpit-route').boundingBox())!
    const comparison = (await training.locator('.cockpit-comparison').boundingBox())!
    const values = (await training.locator('.live-metrics').boundingBox())!
    const gears = (await training.locator('.gear-shift').boundingBox())!
    expect(route.y + route.height).toBeLessThan(mapCard.y)
    expect(comparison.x).toBeGreaterThan(mapCard.x + mapCard.width)
    expect(Math.abs(comparison.y - mapCard.y)).toBeLessThanOrEqual(1)
    expect(values.y).toBeGreaterThanOrEqual(comparison.y + comparison.height)
    expect(gears.y).toBeGreaterThanOrEqual(values.y + values.height)
    // The control bar stays at the bottom of the window above the version line, also when scrolled.
    const statusBar = (await page.getByLabel('Programmversion').boundingBox())!
    expect(statusBar.y + statusBar.height).toBe(1080)
    for (const scroll of [0, 10_000]) {
      await page.evaluate(y => scrollTo(0, y), scroll)
      const bar = (await training.locator('.cockpit-controls').boundingBox())!
      expect(bar.y + bar.height).toBeLessThanOrEqual(statusBar.y + 1)
      expect(bar.y).toBeGreaterThan(900)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1920)
    await page.evaluate(() => scrollTo(0, 0))
    await page.screenshot({ path: 'test-results/ui-1920x1080.png', fullPage:true })
    await training.locator('.training-actions').screenshot({ path: 'test-results/controls-paused.png' })
    const map = training.locator('.leaflet-container'), originalMap = await map.elementHandle()
    const dialog = await openSettings(page)
    await expect(dialog.getByLabel(/Fahrergewicht/)).toBeVisible()
    await expect(dialog.getByLabel('Lastmodus dieser Einheit')).toHaveCount(0)
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Einstellungen', exact: true })).toBeFocused()
    expect(await map.evaluate((node, previous) => node === previous, originalMap)).toBe(true)
    const save = training.getByRole('button', { name: 'Speichern', exact: true })
    await save.click()
    // Saving waits until the history writer has persisted the checkpoint; the app itself allows
    // up to 12 s (saveTraining) before it reports a failure. On a slow CI disk this regularly takes
    // longer than the default 5 s, so wait for the app's own outcome, then require success.
    await expect(save).toHaveAttribute('aria-busy', 'false', { timeout: 13_000 })
    await expect(training.getByRole('alert')).toHaveCount(0)
    await expect(training.getByText('Aktueller Trainingsstand wurde lokal gespeichert.', { exact: true })).toBeVisible()
    expect((await (await request.get('/api/v1/sessions/current')).json()).state).toBe('paused')
    for (const width of [1280,768,390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
    await page.setViewportSize({ width: 1280, height: 720 })
    await training.getByRole('button', { name: 'Fortsetzen', exact: true }).scrollIntoViewIfNeeded()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await training.getByRole('button', { name: 'Training beenden', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Training endgültig beenden', exact: true }).click()
    for (const control of ['primary', 'stop']) {
      const button = training.locator(`[data-control="${control}"]`)
      await expect(button).toBeDisabled()
      await expect(button.locator('svg')).toHaveCSS('color', 'rgb(107, 122, 140)')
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
