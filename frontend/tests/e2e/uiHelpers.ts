import { expect, type Page } from './fixtures'
export async function openImport(page: Page) {
  await page.getByRole('button', { name: 'Strecke importieren', exact: true }).click()
  return page.getByRole('dialog', { name: 'Strecke importieren', exact: true })
}
export async function openSettings(page: Page) {
  await page.getByRole('button', { name: 'Einstellungen', exact: true }).click()
  return page.getByRole('dialog', { name: 'Einstellungen', exact: true })
}
export async function closeSettings(page: Page) {
  await page.getByRole('button', { name: 'Einstellungen schließen', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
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
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
export async function openHistory(page: Page) {
  await page.getByRole('button', { name: 'Trainingshistorie', exact: true }).click()
  return page.getByRole('dialog', { name: 'Trainingshistorie', exact: true })
}
export async function openTool(page: Page, name: string) {
  await page.getByRole('button', { name: 'Werkzeuge', exact: true }).click()
  await page.getByRole('dialog', { name: 'Werkzeuge', exact: true }).getByRole('button', { name, exact: true }).click()
  return page.getByRole('dialog', { name, exact: true })
}
