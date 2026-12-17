import { apiFetch } from './request'
import type { TrainerKind } from './trainers'
export interface TrainerDiagnostics {
  format: 'routeride-trainer-diagnostics'; version: 1; created_at: string; bluetooth_enabled: boolean
  trace?: { started_at: string; limit: number; discarded: number; events: Array<Record<string, string | number | boolean | null>> }
  /** Last read-only „Trainer prüfen“ result, without device name (ADR 0021). Included in the download. */
  trainer_check?: Record<string, unknown> | null
  trainer: null | { source: TrainerKind; state: string; reason: string; connected: boolean
    sample_age_s: number | null; sample_timeout_s: number; fresh: boolean
    heart_rate_bpm?: number | null
    bluetooth_os_error?: number | null
    power_w: number | null; cadence_rpm: number | null; trainer_speed_mps: number | null
    capabilities: null | { simulation: boolean; telemetry_only: boolean; min_grade_pct: number; max_grade_pct: number }
    power_range?: null | { minimum_w: number; maximum_w: number; increment_w: number }
    reported_features: null | { machine_bits: number; target_bits: number }; hardware_validated: false }
}
const finite = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n) && n >= 0
export async function getDiagnostics(signal: AbortSignal): Promise<TrainerDiagnostics> {
  const response = await apiFetch('/api/v1/trainers/diagnostics', { signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]) })
  if (!response.ok) throw new Error('Trainerdiagnose ist nicht erreichbar. Bitte erneut versuchen.')
  const data: TrainerDiagnostics = await response.json()
  const t = data?.trainer
  if (data?.format !== 'routeride-trainer-diagnostics' || data.version !== 1 || typeof data.bluetooth_enabled !== 'boolean'
    || typeof data.created_at !== 'string' || !Number.isFinite(Date.parse(data.created_at)) || t === undefined
    || (data.trace !== undefined && (!data.trace || !Array.isArray(data.trace.events)
      || !Number.isSafeInteger(data.trace.discarded) || !Number.isSafeInteger(data.trace.limit)
      || data.trace.events.length > data.trace.limit))
    || (t !== null && (!['mock', 'ble', 'ble_test', 'ble_simulation', 'ble_gear'].includes(t.source) || typeof t.state !== 'string' || typeof t.reason !== 'string'
      || typeof t.connected !== 'boolean' || typeof t.fresh !== 'boolean' || t.hardware_validated !== false
      || (t.bluetooth_os_error != null && !Number.isSafeInteger(t.bluetooth_os_error))
      || (t.heart_rate_bpm !== undefined && t.heart_rate_bpm !== null && (!Number.isInteger(t.heart_rate_bpm) || t.heart_rate_bpm < 1 || t.heart_rate_bpm > 254))
      || !finite(t.sample_timeout_s) || t.sample_timeout_s <= 0
      || ![t.sample_age_s, t.power_w, t.cadence_rpm, t.trainer_speed_mps].every(n => n === null || finite(n))
      || (t.capabilities !== null && (!t.capabilities || typeof t.capabilities.simulation !== 'boolean'
        || typeof t.capabilities.telemetry_only !== 'boolean' || !Number.isFinite(t.capabilities.min_grade_pct) || !Number.isFinite(t.capabilities.max_grade_pct)))
      || (t.reported_features !== null && (!t.reported_features || ![t.reported_features.machine_bits, t.reported_features.target_bits]
        .every(n => Number.isInteger(n) && n >= 0 && n <= 0xffffffff)))))) throw new Error('Ungültiger Diagnosebericht.')
  return data
}
export function downloadDiagnostics(data: TrainerDiagnostics) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a'); a.href = url; a.download = 'routeride-diagnose.json'; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
