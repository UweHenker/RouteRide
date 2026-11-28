import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import DataBackup from '../src/components/DataBackup'
import { createBackup, downloadBackup, inspectBackup, recoveryBackup, restoreBackup } from '../src/api/backups'
vi.mock('../src/api/backups', () => ({ createBackup: vi.fn(), downloadBackup: vi.fn(), inspectBackup: vi.fn(), recoveryBackup: vi.fn(), restoreBackup: vi.fn() }))
const preview = { sha256: 'a'.repeat(64), schema_version: 4, byte_size: 4, routes: 2, sessions: 3, samples: 40 }
beforeEach(() => { vi.resetAllMocks(); vi.mocked(inspectBackup).mockResolvedValue(preview); vi.mocked(restoreBackup).mockResolvedValue() })
function mount(disabled = false) { const onRestored = vi.fn(), onBusy = vi.fn(); render(<DataBackup sessionId="session" disabled={disabled} onBusy={onBusy} onRestored={onRestored} />); return { onRestored, onBusy } }
test('requires inspection and confirmation and resets both for changed files', async () => {
  const { onRestored } = mount()
  const file = new File(['data'], 'backup.sqlite3')
  fireEvent.change(screen.getByLabelText('Sicherungsdatei auswählen'), { target: { files: [file] } })
  expect(screen.queryByText('Datenbestand jetzt ersetzen')).not.toBeInTheDocument()
  fireEvent.click(screen.getByText('Sicherung prüfen'))
  await screen.findByText(/2 Strecken · 3 Trainings · 40 Messwerte/)
  expect(screen.getByText('Datenbestand jetzt ersetzen')).toBeDisabled()
  fireEvent.click(screen.getByLabelText('Ich möchte den aktuellen Datenbestand vollständig ersetzen.'))
  fireEvent.click(screen.getByText('Datenbestand jetzt ersetzen'))
  await waitFor(() => expect(onRestored).toHaveBeenCalledOnce())
  expect(restoreBackup).toHaveBeenCalledWith(file, preview, 'session', expect.any(AbortSignal))
  fireEvent.change(screen.getByLabelText('Sicherungsdatei auswählen'), { target: { files: [new File(['new'], 'other.sqlite3')] } })
  expect(screen.queryByText('Datenbestand jetzt ersetzen')).not.toBeInTheDocument()
})
test('download uses expected session and busy guard', async () => {
  const { onBusy } = mount()
  const blob = new Blob(['sqlite'])
  vi.mocked(createBackup).mockResolvedValue(blob)
  fireEvent.click(screen.getByText('Datensicherung herunterladen'))
  await waitFor(() => expect(downloadBackup).toHaveBeenCalledWith(blob))
  expect(createBackup).toHaveBeenCalledWith('session', expect.any(AbortSignal))
  expect(onBusy.mock.calls).toEqual([[true], [false]])
})
test('controller or active training blocks writes', () => {
  mount(true)
  expect(screen.getByText('Datensicherung herunterladen')).toBeDisabled()
  expect(screen.getByLabelText('Sicherungsdatei auswählen')).toBeDisabled()
  expect(createBackup).not.toHaveBeenCalled()
})
test('recovery errors visible without claiming success', async () => {
  mount(); vi.mocked(recoveryBackup).mockRejectedValue(new Error('Kein vorheriger Stand'))
  fireEvent.click(screen.getByText('Stand vor letzter Wiederherstellung herunterladen'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Kein vorheriger Stand')
  expect(downloadBackup).not.toHaveBeenCalled()
})
