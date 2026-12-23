import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test, type Page } from './fixtures'
import path from 'node:path'

// #208: performance cockpit (#203–#207) with the real MockTrainer; screenshots of both colour schemes,
// cockpit and map focus at 1366 × 768 and 1920 × 1080. UI pre-acceptance only, no trainer load.

test.afterEach(async ({ request }) => {
  const state = await (await request.get('/api/v1/sessions/current')).json()
  if (state && ['ready', 'running', 'paused'].includes(state.state)) {
    await request.post('/api/v1/sessions/' + state.id + '/actions', { data: { action: 'stop' } })
  }
})

/** Empty without horizontal scrolling; otherwise the widths and the elements whose content is too wide. */
async function overflow(page: Page) {
  return page.evaluate(() => {
    if (document.documentElement.scrollWidth <= innerWidth) return []
    return [`scrollWidth ${document.documentElement.scrollWidth} > ${innerWidth}`,
      ...[...document.querySelectorAll('body *')].filter(el => el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0 && !el.closest('.leaflet-container') && getComputedStyle(el).overflowX === 'visible')
        .slice(0, 12).map(el => `${el.tagName}.${el.getAttribute('class') ?? ''} sw=${el.scrollWidth} cw=${el.clientWidth}`)]
  })
}

async function inViewport(page: Page, name: string) {
  const box = (await page.getByRole('button', { name, exact: true }).boundingBox())!
  const size = page.viewportSize()!
  expect(box.x).toBeGreaterThanOrEqual(0)
  expect(box.x + box.width).toBeLessThanOrEqual(size.width)
  expect(box.y + box.height).toBeLessThanOrEqual(size.height)
}

test('cockpit ride with MockTrainer: both themes, map focus, preview and controls in reach (#208)', async ({ page, request }) => {
  test.setTimeout(120_000)
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.setViewportSize({ width: 1920, height: 1080 })
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
  await prepareInWindow(page)
  const training = page.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
  await expect(page.getByRole('list', { name: 'Trainerverbindung' })).toContainText('MockTrainer, keine Hardware · verbunden')
  await training.getByRole('button', { name: 'Training starten' }).click()
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Training läuft')
  await expect.poll(async () => Number(await page.getByRole('progressbar', { name: 'Streckenfortschritt' }).getAttribute('aria-valuenow') ?? 0)).toBeGreaterThan(0)
  const comparison = page.getByRole('region', { name: '◆ Vergleich mit Originalfahrt' })
  await expect(comparison.getByRole('img', { name: /Schematische Lage/ })).toBeVisible()
  await expect(comparison.locator('.gap-value')).toHaveText(/^[+−]?\d[\d.]* (m|km)$|^[+−]?\d+,\d\d km$/)
  await expect(page.getByLabel('Aktueller Gang')).toContainText(/Gang \d+ \/ \d+/)

  // Profile preview of the next kilometre and back, without effect on the ride.
  const before = (await (await request.get('/api/v1/sessions/current')).json()).state
  await training.getByRole('button', { name: 'Nächste 1 km' }).click()
  await expect(training.getByRole('img', { name: /Vorschau/ })).toBeVisible()
  await expect(training.locator('.profile-facts')).toContainText('Nächster km')
  await training.getByRole('button', { name: 'Gesamt', exact: true }).click()
  expect((await (await request.get('/api/v1/sessions/current')).json()).state).toBe(before)

  for (const theme of ['light', 'dark'] as const) {
    if ((await page.evaluate(() => document.documentElement.dataset.theme)) !== theme) {
      await page.getByRole('button', { name: 'Dunkles Design' }).click()
    }
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    for (const [width, height] of [[1920, 1080], [1366, 768]]) {
      await page.setViewportSize({ width, height })
      expect(await overflow(page)).toEqual([])
      for (const name of ['Pause', 'Training beenden']) await inViewport(page, name)
      await page.evaluate(() => scrollTo(0, 0))
      await page.screenshot({ path: `test-results/cockpit-${theme}-${width}x${height}.png` })
      await page.getByRole('button', { name: 'Kartenfokus' }).click()
      await expect(training).toHaveAttribute('data-view', 'map')
      expect(await overflow(page)).toEqual([])
      for (const name of ['Pause', 'Training beenden']) await inViewport(page, name)
      await page.evaluate(() => scrollTo(0, 0))
      await page.screenshot({ path: `test-results/cockpit-map-focus-${theme}-${width}x${height}.png` })
      await page.getByRole('button', { name: 'Kartenfokus' }).click()
      await expect(training).toHaveAttribute('data-view', 'cockpit')
    }
  }
  // The choice survives a reload; the ride is restored without resuming anything.
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Training läuft')

  // Pause, resume, phones and tablets.
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Pausiert')
  await expect(page.getByRole('button', { name: 'Fortsetzen' })).toContainText('Fortsetzen')
  for (const [width, height] of [[1024, 768], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height })
    expect(await overflow(page)).toEqual([])
    for (const name of ['Fortsetzen', 'Training beenden']) await inViewport(page, name)
    await page.evaluate(() => scrollTo(0, 0))
    await page.screenshot({ path: `test-results/cockpit-dark-${width}x${height}.png` })
  }
  await page.setViewportSize({ width: 1366, height: 768 })
  await page.getByRole('button', { name: 'Dunkles Design' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await stopTraining(page)
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Beendet')
  await expect(page.getByRole('button', { name: 'Training starten' })).toBeDisabled()
  expect(errors).toEqual([])
})

test('Inter comes from RouteRide itself with semibold values, medium labels and regular units (#229)', async ({ page }) => {
  test.setTimeout(60_000)
  const fontRequests: string[] = []
  page.on('request', r => { if (r.resourceType() === 'font') fontRequests.push(r.url()) })
  await page.setViewportSize({ width: 1920, height: 1080 })
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
  await prepareInWindow(page)
  await page.getByRole('button', { name: 'Training starten' }).click()
  await expect(page.getByRole('list', { name: 'Sitzungsstatus' })).toContainText('Training läuft')
  await page.evaluate(() => document.fonts.ready)
  expect(await page.evaluate(() => document.fonts.check('600 48px "Inter Variable"'))).toBe(true)
  expect(fontRequests.length).toBeGreaterThan(0)
  for (const url of fontRequests) expect(new URL(url).hostname).toBe('127.0.0.1')
  const style = (selector: string) => page.locator(selector).first().evaluate(el => {
    const s = getComputedStyle(el)
    return { family: s.fontFamily, weight: s.fontWeight, numeric: s.fontVariantNumeric }
  })
  for (const theme of ['light', 'dark']) {
    if ((await page.evaluate(() => document.documentElement.dataset.theme)) !== theme) {
      await page.getByRole('button', { name: 'Dunkles Design' }).click()
    }
    const value = await style('.live-metrics dd')
    expect(value.family).toMatch(/^"Inter Variable"/)
    expect(value.weight).toBe('600')
    expect(value.numeric).toContain('tabular-nums')
    expect((await style('.metric-gap dd')).weight).toBe('600')
    expect((await style('.gear-number')).weight).toBe('600')
    expect((await style('.gear-number')).numeric).toContain('tabular-nums')
    expect((await style('.live-metrics dt')).weight).toBe('500')
    expect((await style('.metric-unit')).weight).toBe('400')
    expect((await style('.metric-average')).weight).toBe('400')
  }
  // The placeholder stays large and readable: the heart rate has no sensor in the MockTrainer.
  const unknown = page.locator('.live-metrics > div').filter({ hasText: 'Herzfrequenz' }).locator('dd')
  await expect(unknown).toHaveText('Unbekannt')
  expect(parseFloat(await unknown.evaluate(el => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(34)
  await page.evaluate(() => scrollTo(0, 0))
  await page.screenshot({ path: 'test-results/inter-dark-1920x1080.png' })
})

test('comparison values below the gap are twice as large on a wide card and still fit a narrow one (#237)', async ({ page }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1920, height: 1080 })
  await page.goto('/')
  await openImport(page)
  await page.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
  await prepareInWindow(page)
  const values = page.locator('.comparison-metrics > div:not(.metric-gap) dd')
  await expect(values).toHaveCount(3)
  // "Unbekannt" (no pace before the start) is the widest text these cells show.
  await expect(values.nth(1)).toHaveText('Unbekannt')
  for (const [width, height, minimum] of [[1920, 1080, 40], [1366, 768, 24]] as const) {
    await page.setViewportSize({ width, height })
    for (const dd of await values.all()) {
      const box = await dd.evaluate(el => {
        const style = getComputedStyle(el)
        return { size: parseFloat(style.fontSize), lines: Math.round(el.getBoundingClientRect().height / parseFloat(style.lineHeight)),
          overflow: el.scrollWidth > el.clientWidth + 1 }
      })
      expect(box.size).toBeGreaterThanOrEqual(minimum)
      expect(box.size).toBeLessThanOrEqual(40)
      expect(box.lines, (await dd.textContent()) ?? '').toBe(1)
      expect(box.overflow).toBe(false)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
})
