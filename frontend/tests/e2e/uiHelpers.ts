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
  // Closing the import window aborts a running upload. Slow browsers (WebKit on Windows)
  // otherwise close it before the route arrives and the prepare button never appears (#124).
  const dialog = page.getByRole('dialog')
  try {
    await expect(dialog.getByText('Bitte eine Datei einlesen oder eine Bibliotheksstrecke auswählen.')).toHaveCount(0, { timeout: 15000 })
  } catch (error) {
    // Name the import failure instead of a later, misleading wait for the prepare button.
    const messages = await dialog.locator('[role=alert], [role=status]').allInnerTexts()
    throw new Error(`Import im Dialog nicht abgeschlossen. Meldungen: ${messages.join(' | ') || 'keine'}`, { cause: error })
  }
  await page.getByRole('button', { name: 'Zurück zum Training' }).click()
  await page.getByRole('button', { name: 'Mock-Training vorbereiten' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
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
