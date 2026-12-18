import { openImport, prepareInWindow, stopTraining } from './uiHelpers'
import { expect, test, type Page } from './fixtures'
import path from 'node:path'

const origin = 'https://127.0.0.1:8443'
async function login(page: Page) {
  await page.goto(origin)
  await page.getByLabel('Zugangscode', { exact: true }).fill('synthetic-e2e-access-code-32-chars')
  await page.getByRole('button', { name: 'Anmelden', exact: true }).click()
  await expect(page.getByText('Lesemodus – Live-Anzeigen bleiben verfügbar.', { exact: true })).toBeVisible()
}

test('two authenticated browsers share live state and can pause or stop without transferring control', async ({ browser }) => {
  const first = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 768, height: 1024 } })
  const second = await browser.newContext({ ignoreHTTPSErrors: true })
  const a = await first.newPage(), b = await second.newPage()
  const errors: string[] = []
  for (const page of [a, b]) {
    page.on('pageerror', error => errors.push(error.message))
    await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  }
  try {
    expect((await second.request.get(origin + '/api/v1/routes')).status()).toBe(401)
    await login(a)
    await a.getByRole('button', { name: 'Steuerung übernehmen' }).click()
    await expect(a.getByText('Du steuerst das Training.', { exact: true })).toBeVisible()
    await login(b)
    await openImport(b)
    await expect(b.getByLabel('GPX-/FIT-Datei auswählen')).toBeDisabled()
    await b.getByRole('button', { name: 'Strecke importieren schließen', exact: true }).click()
    await openImport(a)
    await expect(b.getByRole('button', { name: 'Steuerung übernehmen' })).toBeDisabled()
    const status = await (await second.request.get(origin + '/api/v1/access')).json()
    expect((await second.request.post(origin + '/api/v1/trainers/scan', {
      headers: { Origin: origin, 'X-RouteRide-CSRF': status.csrf_token }, data: { mode: 'ble_test' },
    })).status()).toBe(409)
    await a.getByLabel('GPX-/FIT-Datei auswählen').setInputFiles(path.resolve('../fixtures/gpx/synthetic-original-ride.gpx'))
    const trainingA = a.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    const trainingB = b.getByRole('region', { name: 'Streckentraining mit MockTrainer' })
    await prepareInWindow(a)
    await expect(trainingA.getByRole('button', { name: 'Training starten' })).toBeEnabled()
    const own = await (await a.request.get(origin + '/api/v1/access')).json()
    const sessionA = await (await a.request.get(origin + '/api/v1/sessions/current')).json()
    expect((await a.request.put(origin + '/api/v1/sessions/' + sessionA.id + '/load-mode', {
      headers: { Origin: origin, 'X-RouteRide-CSRF': own.csrf_token }, data: { mode: 'mock_gear' },
    })).ok()).toBe(true)
    expect((await second.request.put(origin + '/api/v1/sessions/' + sessionA.id + '/load-mode', {
      headers: { Origin: origin, 'X-RouteRide-CSRF': status.csrf_token }, data: { mode: 'simulation' },
    })).status()).toBe(409)
    await trainingA.getByRole('button', { name: 'Einen Gang hochschalten' }).click()
    await expect(trainingB.getByLabel('Aktueller Gang')).toHaveText(/^(Manuell · )?Gang 13 \/ 24$/)
    await expect(trainingB.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
    const current = await (await second.request.get(origin + '/api/v1/sessions/current')).json()
    expect((await second.request.post(origin + '/api/v1/sessions/' + current.id + '/gear', {
      headers: { Origin: origin, 'X-RouteRide-CSRF': status.csrf_token }, data: { direction: 1 },
    })).status()).toBe(409)
    await trainingA.getByRole('button', { name: 'Training starten' }).click()
    await expect(trainingB.getByText('Training läuft', { exact: true })).toBeVisible()
    await expect(trainingB.getByRole('button', { name: 'Pause', exact: true })).toBeEnabled()
    await expect(trainingB.locator('.original-profile-marker')).toBeVisible()
    await trainingB.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(trainingB.getByText('Pausiert', { exact: true })).toBeVisible()
    await expect(trainingB.getByRole('button', { name: 'Fortsetzen', exact: true })).toBeDisabled()
    await trainingA.getByRole('button', { name: 'Fortsetzen', exact: true }).click()
    await expect(trainingB.getByText('Training läuft', { exact: true })).toBeVisible()
    await stopTraining(b)
    await expect(trainingA.getByText('Beendet', { exact: true })).toBeVisible()
    await a.getByRole('button', { name: 'Steuerung freigeben' }).click()
    // Reload preserves the login, observes the free lease, and never starts training.
    await b.reload()
    await b.getByRole('button', { name: 'Steuerung übernehmen' }).click()
    await expect(b.getByText('Du steuerst das Training.', { exact: true })).toBeVisible()
    await expect(trainingB.getByText('Beendet', { exact: true })).toBeVisible()
    await expect.poll(async () => (await (await first.request.get(origin + '/api/v1/history/' + current.id)).json()).session?.status).toBe('stopped')
    expect((await first.request.get(origin + '/api/v1/history/' + current.id + '/csv')).status()).toBe(200)
    await b.getByRole('button', { name: 'Abmelden' }).click()
    await expect(b.getByLabel('Zugangscode', { exact: true })).toBeVisible()
    expect(errors).toEqual([])
  } finally {
    const status = await (await first.request.get(origin + '/api/v1/access')).json()
    if (status.authenticated) {
      const headers = { Origin: origin, 'X-RouteRide-CSRF': status.csrf_token }
      await first.request.post(origin + '/api/v1/access/control', { headers, data: {} })
      const current = await (await first.request.get(origin + '/api/v1/sessions/current')).json()
      if (current && ['ready', 'running', 'paused'].includes(current.state)) {
        await first.request.post(origin + '/api/v1/sessions/' + current.id + '/actions', { headers, data: { action: 'stop' } })
      }
      await first.request.post(origin + '/api/v1/access/logout', { headers, data: {} })
    }
    await first.close(); await second.close()
  }
})
