import { openImport, TILE_NOTICE_MS } from './uiHelpers'
import { expect, test, type Page } from './fixtures'
import path from 'node:path'

async function importMap(page: Page, selectFile = true) {
  const dialog = page.getByRole('dialog', { name: 'Strecke importieren', exact: true })
  if (selectFile) await dialog.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(
    path.resolve('../fixtures/gpx/synthetic-map.gpx'))
  await expect(page.getByRole('heading', { name: 'Synthetische Kartenstrecke' })).toBeVisible()
}

test('map and profile share a point, preserve segments and load street tiles automatically at a 500-m scale', async ({ page }) => {
  test.setTimeout(60_000) // Includes three viewport changes, screenshots and a second import.
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  let tileRequests = 0
  const referers: string[] = []
  // Never send headless test traffic to the public OSM tile service.
  await page.route('https://tile.openstreetmap.org/**', route => {
    tileRequests++
    referers.push(route.request().headers().referer ?? '')
    return route.fulfill({ contentType: 'image/png', body: Buffer.from(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aOc8AAAAASUVORK5CYII=', 'base64') })
  })
  await page.goto('/')
  await openImport(page)
  await importMap(page)
  const map = page.getByRole('region', { name: 'Streckenkarte', exact: true })
  await expect(map.locator('.route-map-line')).toHaveCount(2)
  const firstPath = await map.locator('.route-map-line').first().getAttribute('d')
  expect(firstPath?.match(/L/g)?.length).toBe(3) // Includes the point without elevation.
  await expect(map.locator('.route-map-start')).toHaveCount(2)
  await expect(map.locator('.route-map-finish')).toHaveCount(2)
  await expect(map.locator('.route-map-line').first()).toBeVisible()
  await map.screenshot({ path: 'test-results/route-map-desktop.png' })
  await expect.poll(() => tileRequests).toBeGreaterThan(0)
  await expect(map.locator('.leaflet-control-scale-line')).toHaveText('500 m')
  await expect(map.locator('img.leaflet-tile').first()).toHaveAttribute('referrerpolicy', 'strict-origin-when-cross-origin')
  expect(referers.every(value => value === 'http://127.0.0.1:5173/')).toBe(true)
  const marker = map.locator('.route-map-selected')
  const before = await marker.getAttribute('d')
  await page.getByRole('slider', { name: 'Profilpunkt ansehen' }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(marker).not.toHaveAttribute('d', before!)
  await expect.poll(() => tileRequests).toBeGreaterThan(0)
  await expect(map.getByRole('link', { name: 'OpenStreetMap' })).toBeVisible()
  await map.getByRole('button', { name: 'Vergrößern' }).click()
  await map.getByRole('button', { name: 'Gesamte Strecke' }).click()
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1024 })
    await map.getByRole('button', { name: 'Gesamte Strecke' }).click()
    await expect(map.locator('.route-map-canvas')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  }
  await page.screenshot({ path: 'test-results/route-map-mobile.png', fullPage: true })
  await importMap(page, false)
  await expect(map.locator('img.leaflet-tile').first()).toBeVisible()
  await expect(map.locator('.leaflet-control-scale-line')).toHaveText('500 m')
  expect(errors).toEqual([])
})

test('failed street tiles leave the offline geometry and elevation profile available', async ({ page }) => {
  test.setTimeout(60_000)
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  await page.goto('/')
  await openImport(page)
  await importMap(page)
  const map = page.getByRole('region', { name: 'Streckenkarte', exact: true })
  // #164: the notice appears only after the tile retries (2 + 5 + 15 s).
  await expect(map.getByRole('alert')).toContainText('Streckenlinie und Höhenprofil bleiben verfügbar', { timeout: TILE_NOTICE_MS })
  await expect(map.locator('.route-map-line')).toHaveCount(2)
  await expect(page.getByRole('img', { name: /Höhenprofil der importierten Strecke/ })).toBeVisible()
  await expect(map.getByRole('button', { name: 'OpenStreetMap laden' })).toHaveCount(0)
})
