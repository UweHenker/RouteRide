import { apiFetch } from './request'
export interface PhysicsRequest {
  power_w: number | null
  grade_pct: number | null
  duration_s: number
  initial_speed_mps: number
  total_mass_kg: number
  wind_mps: number
}

export interface PhysicsResult {
  speed_mps: number
  distance_m: number
  integrated_s: number
  blocked_reason: 'missing_power' | 'missing_grade' | null
}

export async function previewPhysics(input: PhysicsRequest, signal: AbortSignal): Promise<PhysicsResult> {
  const response = await apiFetch('/api/v1/physics/preview', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
  })
  const data: unknown = await response.json()
  if (!response.ok) {
    const detail = (data as { detail?: { message?: unknown } })?.detail
    throw new Error(typeof detail?.message === 'string'
      ? detail.message : 'Berechnung fehlgeschlagen. Bitte Eingaben und Verbindung prüfen.')
  }
  if (typeof data !== 'object' || data === null) throw new Error('Ungültige Physikantwort.')
  const result = data as Record<string, unknown>
  if (['speed_mps', 'distance_m', 'integrated_s'].some(key =>
    typeof result[key] !== 'number' || !Number.isFinite(result[key]) || result[key] < 0)
    || (result.blocked_reason !== null && result.blocked_reason !== 'missing_power'
      && result.blocked_reason !== 'missing_grade')
    || (result.integrated_s as number) > input.duration_s
    || (result.blocked_reason !== null && (result.integrated_s !== 0 || result.distance_m !== 0))) {
    throw new Error('Ungültige Physikantwort.')
  }
  return data as PhysicsResult
}
