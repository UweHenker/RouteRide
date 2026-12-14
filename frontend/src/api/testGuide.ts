import { apiFetch } from './request'
export interface GuideStatus {
  active: boolean; folder: string | null; archive: string | null; step: number
  saved_at: string | null; error: string | null; reason: string | null
  session_id?: string | null; route_matches?: boolean
  waypoints?: { session_id: string; index: number; result: string }[]
  files: string[]; observations: { step: number; result: string; at: string }[]
}
export async function guideRequest(action: '' | 'start' | 'finish' | 'observation' | 'waypoint', signal: AbortSignal, body?: unknown): Promise<GuideStatus> {
  const response = await apiFetch('/api/v1/test-guide' + (action ? '/' + action : ''), {
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    ...(action ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) } : {}),
  })
  if (!response.ok) throw new Error('Testaufzeichnung nicht erreichbar. Backend und Speicher prüfen.')
  const d: GuideStatus = await response.json()
  if (!d || typeof d.active !== 'boolean' || !Number.isInteger(d.step) || d.step < 0 || d.step > 10
    || ![d.folder, d.saved_at, d.error, d.reason].every(v => v === null || typeof v === 'string')
    || !Array.isArray(d.files) || !d.files.every(f => typeof f === 'string')) throw new Error('Ungültiger Status der Testaufzeichnung.')
  return d
}
export async function guideRoute(signal: AbortSignal) {
  const response = await apiFetch('/api/v1/test-guide/route', { signal })
  if (!response.ok) throw new Error('Teststrecke konnte nicht geladen werden.')
  return new File([await response.blob()], 'RouteRide-Gefuehrter-Test.gpx', { type: 'application/gpx+xml' })
}
