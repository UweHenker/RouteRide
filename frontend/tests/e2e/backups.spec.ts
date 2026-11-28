import { expect, test } from './fixtures'
import fs from 'node:fs/promises'
import path from 'node:path'

test('backup download, inspect, confirmed restore and recovery preserve data', async ({ page, request }, info) => {
  const source = (await fs.readFile(path.resolve('../fixtures/gpx/synthetic-mvp.gpx'), 'utf8')).replace('</name>', ' Backup-Test</name>')
  const saved = await request.post('/api/v1/routes/saved', { data: source, headers: { 'Content-Type': 'application/gpx+xml' } })
  expect(saved.ok()).toBe(true)
  const id = (await saved.json()).route.id
  try {
    await page.goto('/')
    await page.getByRole('button', { name: 'Einstellungen', exact: true }).click()
    await page.getByText('Datensicherung und Wiederherstellung', { exact: true }).first().click()
    const region = page.getByRole('region', { name: 'Datensicherung', exact: true })
    const wait = page.waitForEvent('download')
    await region.getByRole('button', { name: 'Datensicherung herunterladen', exact: true }).click()
    const backup = await wait
    const file = info.outputPath('roundtrip.sqlite3')
    await backup.saveAs(file)
    expect((await fs.readFile(file)).subarray(0, 15).toString()).toBe('SQLite format 3')
    expect((await request.delete('/api/v1/routes/' + id)).ok()).toBe(true)
    await region.getByLabel('Sicherungsdatei auswählen').setInputFiles(file)
    await region.getByRole('button', { name: 'Sicherung prüfen', exact: true }).click()
    const replace = region.getByRole('button', { name: 'Datenbestand jetzt ersetzen' })
    await expect(replace).toBeDisabled()
    await region.getByLabel('Ich möchte den aktuellen Datenbestand vollständig ersetzen.').check()
    await replace.click()
    await expect.poll(async () => (await request.get('/api/v1/routes/' + id)).status()).toBe(200)
    await expect(page.getByRole('dialog')).toHaveCount(0)
    expect(await (await request.get('/api/v1/sessions/current')).json()).toBeNull()
    const recovery = await request.post('/api/v1/backups/recovery')
    expect(recovery.ok()).toBe(true)
    const inspected = await request.post('/api/v1/backups/inspect', { data: await recovery.body(), headers: { 'Content-Type': 'application/octet-stream' } })
    expect(inspected.ok()).toBe(true)
    await info.attach('backup-preview.json', { body: JSON.stringify(await inspected.json()), contentType: 'application/json' })
  } finally { await request.delete('/api/v1/routes/' + id) }
})
