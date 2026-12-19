import { apiFetch } from './request'
import type { TrainerKind } from './trainers'
export interface RecordedMetric { average: number | null; measured_s: number; coverage_pct: number | null }
export interface TrainingAnalysis {
  version: 1; session_id: string; last_sequence: number; trainer_type: TrainerKind
  status: 'completed' | 'stopped' | 'fault' | 'interrupted' | 'recording_error'
  active_s: number; power: RecordedMetric; cadence: RecordedMetric; heart_rate: RecordedMetric
  max_heart_rate_bpm: number | null; work_kj: number | null; recording_incomplete: boolean
  /** #176: summary of the ride. */
  distance_m: number; average_speed_mps: number | null; ascent_m: number | null
}
const nonnegative = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0
function validMetric(v: RecordedMetric | undefined, seconds: number): v is RecordedMetric {
  return !!v && nonnegative(v.measured_s) && v.measured_s <= seconds + 1e-6
    && (v.measured_s === 0 ? v.average === null : nonnegative(v.average))
    && (seconds === 0 ? v.coverage_pct === null : nonnegative(v.coverage_pct) && v.coverage_pct <= 100
      && Math.abs(v.coverage_pct - Math.min(100, v.measured_s / seconds * 100)) < 1e-5)
}
export function validAnalysis(v: TrainingAnalysis, id: string): boolean {
  return !!v && v.version === 1 && v.session_id === id && Number.isInteger(v.last_sequence)
    && v.last_sequence >= 1 && v.last_sequence <= 100000
    && ['mock', 'ble', 'ble_test', 'ble_simulation', 'ble_gear'].includes(v.trainer_type)
    && ['completed', 'stopped', 'fault', 'interrupted', 'recording_error'].includes(v.status)
    && typeof v.recording_incomplete === 'boolean' && nonnegative(v.active_s)
    && nonnegative(v.distance_m) && (v.ascent_m === null || nonnegative(v.ascent_m))
    && (v.active_s === 0 ? v.average_speed_mps === null
      : nonnegative(v.average_speed_mps) && Math.abs(v.average_speed_mps - v.distance_m / v.active_s) < 1e-6 * Math.max(1, v.average_speed_mps))
    && [v.power, v.cadence, v.heart_rate].every(m => validMetric(m, v.active_s))
    && (v.heart_rate.average === null || v.heart_rate.average >= 1 && v.heart_rate.average <= 254)
    && (v.max_heart_rate_bpm === null || Number.isInteger(v.max_heart_rate_bpm) && v.max_heart_rate_bpm >= 1 && v.max_heart_rate_bpm <= 254)
    && (v.heart_rate.average === null || v.max_heart_rate_bpm !== null && v.max_heart_rate_bpm >= v.heart_rate.average - 1e-6)
    && (v.power.measured_s === 0 ? v.work_kj === null : nonnegative(v.work_kj)
      && Math.abs(v.work_kj - v.power.average! * v.power.measured_s / 1000) < 1e-6 * Math.max(1, v.work_kj))
}
function delay(signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) { reject(signal.reason); return }
    const abort = () => { clearTimeout(timer); reject(signal.reason) }
    const timer = setTimeout(() => { signal.removeEventListener('abort', abort); resolve() }, 400)
    signal.addEventListener('abort', abort, { once: true })
  })
}
export async function loadAnalysis(id: string, source: AbortSignal): Promise<TrainingAnalysis> {
  const deadline = AbortSignal.timeout(20000), signal = AbortSignal.any([source, deadline])
  try {
    for (;;) {
      const response = await apiFetch('/api/v1/history/' + encodeURIComponent(id) + '/analysis', { signal })
      const data = await response.json()
      if (response.status === 404 && data?.detail?.code === 'history_not_found'
        || response.status === 409 && data?.detail?.code === 'analysis_pending') { await delay(signal); continue }
      if (!response.ok) throw new Error(typeof data?.detail?.message === 'string' ? data.detail.message : 'Trainingsbilanz nicht verfügbar.')
      if (!validAnalysis(data, id)) throw new Error('Ungültige Trainingsbilanz.')
      return data
    }
  } catch (error) {
    if (!source.aborted && deadline.aborted) throw new Error('Die Bilanz ist noch nicht verfügbar. Speicherung prüfen und erneut laden.', { cause: error })
    throw error
  }
}
