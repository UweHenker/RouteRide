import type { APIRequestContext, Locator } from '@playwright/test'
import { expect, type Page } from './fixtures'
import type { TrainingSession } from '../../src/api/sessions'

export async function currentSession(request: APIRequestContext): Promise<TrainingSession> {
  return (await request.get('/api/v1/sessions/current')).json()
}
/** The click only sends the command; values are final once the backend reports the pause. */
export async function pauseTraining(scope: Page | Locator, request: APIRequestContext): Promise<TrainingSession> {
  await scope.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect.poll(async () => (await currentSession(request)).state).toBe('paused')
  return currentSession(request)
}
/** Leaving the import dialog aborts a running upload, so wait until the file has been read. */
export async function importFinished(page: Page) {
  await expect(page.getByRole('dialog', { name: 'Strecke importieren', exact: true })
    .getByRole('button', { name: 'In Bibliothek speichern' })).toBeVisible()
}
export async function openImport(page: Page) {
  const dialog = page.getByRole('dialog', { name: 'Strecke importieren', exact: true })
  // With a preferred trainer RouteRide opens the import dialog by itself at start.
  if (!await dialog.isVisible()) await page.getByRole('button', { name: 'Strecke importieren', exact: true }).click()
  return dialog
}
/** The load mode is a test interface only; the settings dialog no longer offers it. */
export async function setLoadMode(request: APIRequestContext, mode: 'simulation' | 'mock_gear', headers: Record<string, string> = {}) {
  const current = await (await request.get('/api/v1/sessions/current')).json()
  const response = await request.put('/api/v1/sessions/' + current.id + '/load-mode', { data: { mode }, headers })
  expect(response.ok()).toBe(true)
  return response.json()
}
export async function openSettings(page: Page) {
  await page.getByRole('button', { name: 'Einstellungen', exact: true }).click()
  return page.getByRole('dialog', { name: 'Einstellungen', exact: true })
}
export async function closeSettings(page: Page) {
  await page.getByRole('button', { name: 'Einstellungen schließen', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
/** The trainer mode lives in the settings since ADR 0026; the main screen only shows the status. */
export async function selectTrainerMode(page: Page, mode: 'ble_gear' | 'ble' | 'manual') {
  const importDialog = page.getByRole('dialog', { name: 'Strecke importieren', exact: true })
  if (await importDialog.isVisible()) await page.getByRole('button', { name: 'Strecke importieren schließen', exact: true }).click()
  const settings = await openSettings(page)
  await settings.getByLabel('Trainereinstellung', { exact: true }).selectOption(mode)
  await closeSettings(page)
}
export async function prepareInWindow(page: Page) {
  // Closing the import dialog unmounts GPXImport and aborts a running upload, so wait until the
  // selected file or library route has become the training candidate before leaving the dialog.
  const dialog = page.getByRole('dialog', { name: 'Strecke importieren', exact: true })
  await expect(dialog.getByText('Bitte eine Datei einlesen oder eine Bibliotheksstrecke auswählen.')).toHaveCount(0)
  await page.getByRole('button', { name: 'Zurück zum Training' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  // Before preparing, the region is still named after the previous ride's trainer.
  const training = page.getByRole('region', { name: /^Streckentraining mit / })
  await training.getByRole('button', { name: 'Mock-Training vorbereiten' }).click()
  // The prepare button lives outside any dialog, so wait for the prepared session itself:
  // callers read /sessions/current right after this helper and must not see the previous ride.
  await expect(training.getByText('Trainerverbindung und Fähigkeiten werden vorbereitet …')).toHaveCount(0)
  await expect(training.getByText('Bereit', { exact: true })).toBeVisible()
}
export async function stopTraining(page: Page) {
  await page.getByRole('button', { name: 'Training beenden', exact: true }).click()
  await page.getByRole('dialog', { name: 'Training beenden?' }).getByRole('button', { name: 'Training endgültig beenden' }).click()
  await expect(page.getByRole('dialog', { name: 'Training beenden?' })).toHaveCount(0)
  await expect.poll(async () => (await currentSession(page.request)).state).toBe('finished')
  // #176: a recorded ride opens its summary once the page has seen the end; without a ride there is none.
  if (!['disabled', 'not_started'].includes((await currentSession(page.request)).recording_status)) {
    await page.getByRole('dialog', { name: 'Zusammenfassung', exact: true })
      .getByRole('button', { name: 'Zusammenfassung schließen' }).click()
  }
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
/** #176: reaching the route goal opens the summary; it shows the five values and is closed again. */
export async function closeSummary(page: Page) {
  const summary = page.getByRole('dialog', { name: 'Zusammenfassung', exact: true })
  await expect(summary.getByRole('link', { name: 'Als PDF speichern' })).toBeVisible({ timeout: 25_000 })
  await summary.getByRole('button', { name: 'Zusammenfassung schließen' }).click()
  await expect(summary).toHaveCount(0)
}
export async function openHistory(page: Page) {
  await page.getByRole('button', { name: 'Trainingshistorie', exact: true }).click()
  return page.getByRole('dialog', { name: 'Trainingshistorie', exact: true })
}
export async function openDiagnostics(page: Page) {
  const settings = await openSettings(page)
  await settings.getByRole('button', { name: 'Trainerdiagnose und Bericht', exact: true }).click()
  return page.getByRole('dialog', { name: 'Trainerdiagnose und Bericht', exact: true })
}
/** #164: the map notice for failed tiles appears after three retries (2 + 5 + 15 s, RouteMap TILE_RETRY_DELAYS_MS). */
export const TILE_NOTICE_MS = 30_000

/** Rides from a file keep their route in the library (ADR 0048); start a library test empty. */
export async function clearLibrary(request: APIRequestContext) {
  const routes: { id: string }[] = (await (await request.get('/api/v1/routes?limit=100')).json()).routes
  for (const route of routes) expect((await request.delete('/api/v1/routes/' + route.id)).status()).toBe(204)
}
