import { apiFetch } from './request'

async function request(path: string, signal: AbortSignal, body?: unknown): Promise<unknown> {
  const response = await apiFetch('/api/v1/' + path, { signal,
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) })
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message
    throw new Error(typeof message === 'string' ? message : 'Aktion fehlgeschlagen.')
  }
  return data
}
function delay(signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) { reject(signal.reason); return }
    const abort = () => { clearTimeout(timer); reject(signal.reason) }
    const timer = setTimeout(() => { signal.removeEventListener('abort', abort); resolve() }, 400)
    signal.addEventListener('abort', abort, { once: true })
  })
}
export async function saveTraining(id: string, source: AbortSignal): Promise<void> {
  const signal = AbortSignal.any([source, AbortSignal.timeout(12000)])
  const value = await request('sessions/' + encodeURIComponent(id) + '/save', signal, {}) as { session_id?: unknown; sequence?: unknown } | null
  if (!value || value.session_id !== id || !Number.isSafeInteger(value.sequence) || (value.sequence as number) < 1
    || (value.sequence as number) > 100000) throw new Error('Ungültiger Speichercheckpoint.')
  while (!signal.aborted) {
    const checkpoint = await request('history/' + encodeURIComponent(id) + '/checkpoint?sequence=' + value.sequence, signal) as {
      session_id?: unknown; sequence?: unknown; failed?: unknown; persisted?: unknown
    } | null
    if (!checkpoint || checkpoint.session_id !== id || checkpoint.sequence !== value.sequence
      || typeof checkpoint.failed !== 'boolean' || typeof checkpoint.persisted !== 'boolean') throw new Error('Ungültige Speicherbestätigung.')
    if (checkpoint.failed) throw new Error('Trainingsaufzeichnung ist unvollständig. Bitte lokalen Speicher prüfen.')
    if (checkpoint.persisted) return
    await delay(signal)
  }
  throw new Error('Speicherbestätigung nicht rechtzeitig erhalten. Bitte Historie prüfen.')
}
export async function exitApplication(id: string | null, source: AbortSignal): Promise<boolean> {
  const data = await request('application/exit', AbortSignal.any([source, AbortSignal.timeout(20000)]), {
    expected_session_id: id,
  }) as { server_shutdown?: unknown } | null
  if (!data || typeof data.server_shutdown !== 'boolean') throw new Error('Ungültige Bestätigung des Anwendungsendes.')
  return data.server_shutdown
}
