import { apiFetch } from './request'
import { validRouteId } from './library'
import type { TrainerKind } from './trainers'

export interface StageResult {
  stage: number; target_w: number; samples: number; mean_w: number | null
  min_w: number | null; max_w: number | null; deviation_w: number | null
  tolerance_w: number; within_tolerance: boolean | null
}
export interface TrainerTest {
  session_id: string; source: TrainerKind; state: string
  status: 'idle' | 'running' | 'finished' | 'fault'; test_id: string | null
  reason: string; can_start: boolean; target_power_w: number | null
  power_range: { min_w: number; max_w: number; step_w: number } | null
  capability_note: string; remaining_s: number; stop_confirmed: boolean | null
  power_w: number | null; cadence_rpm: number | null; sample_age_s: number | null
  fixed_mode?: boolean; can_start_power_steps?: boolean; fixed_requested_w?: number
  fixed_confirmed_w?: number | null; fixed_phase?: string; fixed_elapsed_s?: number
  fixed_max_torque_nm?: number; fixed_plateaus_w?: number[]
  fixed_stage?: number | null; fixed_stage_count?: number
  fixed_hold_remaining_s?: number | null; fixed_next_target_w?: number | null
  fixed_programme?: { target_w: number; hold_s: number }[]; fixed_max_s?: number
  fixed_soft_limit?: boolean; fixed_settle_s?: number
  fixed_stage_results?: StageResult[]
  hardware_validated: false
}
/** Server watchdog of the stationary power programme (backend fixed_power_test.MAX_SECONDS). */
export const FIXED_TEST_MAX_S = 720
const finite = (v: unknown) => typeof v === 'number' && Number.isFinite(v) && v >= 0
const optional = (v: unknown) => v === null || finite(v)
export async function trainerTest(sessionId: string, signal: AbortSignal,
  command?: { action: 'start' | 'stop' | 'start_power_steps'; test_id: string | null }): Promise<TrainerTest> {
  const response = await apiFetch('/api/v1/trainers/test/' + sessionId, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    ...(command ? { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...command, confirmed: true,
        ...(command.action === 'start_power_steps' ? { version: /^\d+\.\d+\.\d+$/.test(import.meta.env.VITE_ROUTERIDE_VERSION || '') ? import.meta.env.VITE_ROUTERIDE_VERSION : 'Entwicklung' } : {}),
      }) } : {}),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data?.detail?.message === 'string'
    ? data.detail.message : 'Ersttest konnte nicht geladen werden.')
  if (!data || data.session_id !== sessionId || !validRouteId(data.session_id)
    || !['mock','ble','ble_test','ble_simulation', 'ble_gear'].includes(data.source)
    || !['disconnected','connecting','ready','running','paused','finished','fault'].includes(data.state)
    || !['idle','running','finished','fault'].includes(data.status)
    || !(data.test_id === null || validRouteId(data.test_id))
    || typeof data.reason !== 'string' || typeof data.capability_note !== 'string'
    || typeof data.can_start !== 'boolean' || data.hardware_validated !== false
    || !optional(data.power_w) || !optional(data.cadence_rpm) || !optional(data.sample_age_s)
    || !finite(data.remaining_s) || data.remaining_s > (data.fixed_mode === true ? FIXED_TEST_MAX_S : 10)
    || !(data.stop_confirmed === null || typeof data.stop_confirmed === 'boolean')
    || !(data.target_power_w === null || Number.isInteger(data.target_power_w)
      && data.target_power_w >= 5 && data.target_power_w <= 20)
    || !(data.power_range === null || data.power_range && finite(data.power_range.min_w)
      && finite(data.power_range.max_w) && data.power_range.max_w >= data.power_range.min_w
      && finite(data.power_range.step_w) && data.power_range.step_w > 0)
    || data.fixed_mode !== undefined && typeof data.fixed_mode !== 'boolean'
    || data.can_start_power_steps !== undefined && typeof data.can_start_power_steps !== 'boolean'
    || data.fixed_mode === true && (data.source !== 'ble_gear' || !finite(data.fixed_requested_w)
      || data.fixed_requested_w > 200 || !optional(data.fixed_confirmed_w)
      || data.fixed_confirmed_w > 200 || !finite(data.fixed_elapsed_s) || data.fixed_elapsed_s > FIXED_TEST_MAX_S
      || data.fixed_max_torque_nm !== 30 || typeof data.fixed_phase !== 'string'
      || data.fixed_hold_remaining_s !== undefined && !optional(data.fixed_hold_remaining_s)
      || data.fixed_stage != null && !(Number.isInteger(data.fixed_stage)
        && data.fixed_stage >= 1 && data.fixed_stage <= 4))
    || data.fixed_stage_results !== undefined && !(Array.isArray(data.fixed_stage_results)
      && data.fixed_stage_results.length <= 4 && data.fixed_stage_results.every(
        (r: StageResult) => Number.isInteger(r?.stage) && finite(r.target_w) && finite(r.samples)
          && optional(r.mean_w) && finite(r.tolerance_w)
          && (r.within_tolerance === null || typeof r.within_tolerance === 'boolean')))
    || data.fixed_programme !== undefined && !(Array.isArray(data.fixed_programme)
      && data.fixed_programme.every((s: { target_w: unknown; hold_s: unknown }) =>
        Number.isInteger(s?.target_w) && finite(s.target_w) && (s.target_w as number) <= 200
        && finite(s.hold_s)))
    || data.can_start_power_steps === true && (data.source !== 'ble_gear' || data.state !== 'ready'
      || data.status !== 'idle' || !data.power_range)
    || data.can_start && (data.status !== 'idle' || data.state !== 'ready'
      || data.source === 'mock' || data.target_power_w === null || !data.power_range)
    || data.status !== 'idle' && data.test_id === null) {
    throw new Error('Ungültiger Ersttest-Status.')
  }
  return data
}
