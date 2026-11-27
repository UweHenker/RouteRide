import { expect, type Page } from '@playwright/test'
export async function openImport(page: Page) {
  await page.getByRole('button', { name: 'GPX-File importieren und einlesen', exact: true }).click()
  return page.getByRole('dialog', { name: 'GPX-File importieren und einlesen', exact: true })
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
  await page.getByRole('dialog').getByRole('button', { name: 'Mock-Training vorbereiten' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
export async function stopTraining(page: Page) {
  await page.getByRole('button', { name: 'Training beenden', exact: true }).click()
  await page.getByRole('dialog', { name: 'Training beenden?' }).getByRole('button', { name: 'Training endgültig beenden' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
export async function tools(page: Page) {
  const dialog = await openSettings(page)
  await dialog.getByText('Testwerkzeuge ohne Hardware', { exact: true }).click()
}
