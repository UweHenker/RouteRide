import { apiFetch } from './request'
export const maxBackupBytes = 256 * 1024 * 1024
export interface BackupPreview { sha256: string; schema_version: number; byte_size: number; routes: number; sessions: number; samples: number }
async function response(path: string, signal: AbortSignal, init: RequestInit = {}) {
  const result = await apiFetch('/api/v1/backups/' + path, { ...init, method: 'POST', signal: AbortSignal.any([signal, AbortSignal.timeout(120000)]) })
  if (!result.ok) {
    const body = await result.json().catch(() => null)
    throw new Error(typeof body?.detail?.message === 'string' ? body.detail.message : 'Datensicherung fehlgeschlagen.')
  }
  return result
}
export async function createBackup(id: string | null, signal: AbortSignal): Promise<Blob> {
  return (await response('create', signal, { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expected_session_id: id }) })).blob()
}
export async function recoveryBackup(signal: AbortSignal): Promise<Blob> {
  return (await response('recovery', signal)).blob()
}
export async function inspectBackup(file: File, signal: AbortSignal): Promise<BackupPreview> {
  if (!file.size || file.size > maxBackupBytes) throw new Error('Bitte eine Sicherung bis 256 MiB auswählen.')
  const data = await (await response('inspect', signal, { headers: { 'Content-Type': 'application/octet-stream' }, body: file })).json() as BackupPreview
  if (!data || !/^[a-f0-9]{64}$/.test(data.sha256) || data.schema_version !== 4
    || ![data.byte_size, data.routes, data.sessions, data.samples].every(n => Number.isSafeInteger(n) && n >= 0)
    || data.byte_size !== file.size) throw new Error('Ungültige Sicherungsvorschau.')
  return data
}
export async function restoreBackup(file: File, preview: BackupPreview, id: string | null, signal: AbortSignal): Promise<void> {
  const query = new URLSearchParams({ confirm: 'ERSETZEN', expected_sha256: preview.sha256 })
  if (id) query.set('expected_session_id', id)
  const data = await (await response('restore?' + query, signal, { headers: { 'Content-Type': 'application/octet-stream' }, body: file })).json()
  if (data?.restored !== true || data?.recovery_available !== true) throw new Error('Wiederherstellung nicht bestätigt. Bitte aktuellen Stand neu laden und prüfen.')
}
export function downloadBackup(blob: Blob, prefix = 'routeride-backup') {
  const url = URL.createObjectURL(blob), a = document.createElement('a')
  a.href = url; a.download = prefix + '-' + new Date().toISOString().replace(/[:.]/g, '-') + '.sqlite3'; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
