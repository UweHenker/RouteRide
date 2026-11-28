import { expect, test } from './fixtures'
import { closeSettings, openImport, openSettings, prepareInWindow } from './uiHelpers'
import path from 'node:path'
import { readFile } from 'node:fs/promises'

test('imports FIT, restores its library route, rides to target and downloads a reimportable FIT activity', async ({ page, request }, info) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1920, height: 1080 })
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  let routeId: string | undefined
  try {
    await page.goto('/')
    await openImport(page)
    await expect(page.getByLabel('GPX-/FIT-Datei auswählen')).toHaveAttribute('accept', /\.fit/)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/fit/synthetic-course.fit'))
    await page.getByRole('button', { name: 'Datei einlesen', exact: true }).click()
    await expect(page.getByText('Synthetische FIT-Strecke', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'In Bibliothek speichern' }).click()
    await expect(page.getByText('Strecke in der Bibliothek gespeichert.', { exact: true })).toBeVisible()
    routeId = (await (await request.get('/api/v1/routes')).json()).routes
      .find((r: { name: string }) => r.name === 'Synthetische FIT-Strecke')?.id
    expect(routeId).toBeTruthy()
    await page.reload()
    await openImport(page)
    await page.getByRole('button', { name: 'Strecke auswählen: Synthetische FIT-Strecke', exact: true }).click()
    await prepareInWindow(page)
    const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    const current = async () => (await (await request.get('/api/v1/sessions/current')).json())
    await expect(training.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    const sid: string = (await current()).id
    await expect(training.locator('.profile-sample')).toHaveCount(0)
    await expect(training.locator('.profile-line')).toHaveAttribute('d', /C/)
    await expect(training.getByRole('button', { name: 'Training zentrieren' })).toHaveCount(0)
    await expect(training.locator('.leaflet-control-scale-line')).toHaveText('500 m')
    await training.getByRole('button', { name: 'Training starten' }).click()
    await expect(training.locator('.live-profile-marker')).toBeVisible()
    await expect.poll(async () => (await current()).distance_m).toBeGreaterThan(0)
    await training.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(training.getByText('Pausiert', { exact: true })).toBeVisible()
    await page.waitForTimeout(1200)
    await training.getByRole('button', { name: 'Fortsetzen' }).click()
    await expect(training.getByText('Streckenziel erreicht.', { exact: true })).toBeVisible({ timeout: 45_000 })
    await training.screenshot({ path: 'test-results/fit-elevation-profile.png' })
    await openSettings(page)
    await page.getByText('Trainingshistorie und CSV', { exact: true }).click()
    const history = page.getByRole('region', { name: 'Trainingshistorie', exact: true })
    await history.locator('.history-list > li').filter({ hasText: 'Synthetische FIT-Strecke' })
      .getByRole('button', { name: /Details zu/ }).click()
    const downloadEvent = page.waitForEvent('download')
    await history.getByRole('button', { name: 'FIT herunterladen', exact: true }).click()
    const download = await downloadEvent
    expect(download.suggestedFilename()).toBe('routeride-' + sid + '.fit')
    const bytes = await readFile((await download.path())!)
    expect(bytes.subarray(8, 12).toString()).toBe('.FIT')
    const exported = await request.get('/api/v1/history/' + sid + '/fit')
    expect(exported.status()).toBe(200)
    expect(bytes.equals(await exported.body())).toBe(true)
    await info.attach('synthetic-training.fit', { body: bytes, contentType: 'application/vnd.ant.fit' })
    await closeSettings(page)
    await openImport(page)
    await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles({
      name: 'exported.fit', mimeType: 'application/vnd.ant.fit', buffer: bytes,
    })
    await page.getByRole('button', { name: 'Datei einlesen', exact: true }).click()
    await expect(page.getByText('FIT-Aktivität', { exact: true })).toBeVisible()
    await expect(page.getByText('Datei erfolgreich eingelesen.', { exact: true })).toBeVisible()
    expect(errors).toEqual([])
  } finally {
    const current = await (await request.get('/api/v1/sessions/current')).json()
    if (current && ['ready', 'running', 'paused'].includes(current.state)) {
      await request.post('/api/v1/sessions/' + current.id + '/actions', { data: { action: 'stop' } })
    }
    if (routeId) await request.delete('/api/v1/routes/' + routeId)
  }
})
