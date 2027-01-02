import { expect, test } from './fixtures'

test('the info dialog opens by keyboard, stays readable in a small window and closes with Escape (#274)', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveTitle('FreiRad')
  const info = page.getByRole('navigation', { name: 'Hauptmenü' }).getByRole('button', { name: 'Info', exact: true })
  for (const [width, height] of [[1366, 768], [390, 500]]) {
    await page.setViewportSize({ width, height })
    await info.focus()
    await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog', { name: 'Info', exact: true })
    await expect(dialog.getByText('FreiRad', { exact: true }).first()).toBeVisible()
    await expect(dialog.getByText(/^Version \S+/)).toBeVisible()
    await dialog.getByText(/wenn du lieber drinnen bleibst/).scrollIntoViewIfNeeded()
    await expect(dialog.getByText(/wenn du lieber drinnen bleibst/)).toBeInViewport()
    expect(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true)
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    await expect(info).toBeFocused()
  }
})
