import { apiFetch } from './request'
export interface DemoState {
  state: 'disconnected' | 'connected' | 'fault'
  power_w: number | null
  speed_mps: number | null
  cadence_rpm: number | null
  sample_age_s: number | null
  grade_pct: number | null
  sample_count: number
  message: string
}

export type DemoAction = 'connect' | 'disconnect' | 'simulation' | 'stop' | 'fault'

export async function demoRequest(
  signal: AbortSignal, action?: DemoAction, grade_pct?: number,
): Promise<DemoState> {
  const response = await apiFetch(action ? '/api/v1/demo/actions' : '/api/v1/demo', {
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
    ...(action ? {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, ...(grade_pct !== undefined ? { grade_pct } : {}) }),
    } : {}),
  })
  if (!response.ok) throw new Error('Demo-Befehl fehlgeschlagen. Bitte Verbindung und Zustand prüfen.')
  const data: unknown = await response.json()
  if (typeof data !== 'object' || data === null) throw new Error('Ungültige Demo-Antwort.')
  const item = data as Record<string, unknown>
  const nullableNumbers = ['power_w', 'speed_mps', 'cadence_rpm', 'sample_age_s', 'grade_pct']
  if (!['disconnected', 'connected', 'fault'].includes(String(item.state))
    || typeof item.message !== 'string'
    || typeof item.sample_count !== 'number' || !Number.isInteger(item.sample_count)
    || nullableNumbers.some(key => item[key] !== null
      && (typeof item[key] !== 'number' || !Number.isFinite(item[key])))) {
    throw new Error('Ungültige Demo-Antwort.')
  }
  return data as DemoState
}
