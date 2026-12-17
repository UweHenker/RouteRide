import { apiFetch } from './request'
import { validRouteId } from './library'
import type { TrainerKind } from './trainers'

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
  hardware_validated: false
}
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
    || !finite(data.remaining_s) || data.remaining_s > (data.fixed_mode === true ? 180 : 10)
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
      || data.fixed_confirmed_w > 200 || !finite(data.fixed_elapsed_s) || data.fixed_elapsed_s > 180
      || data.fixed_max_torque_nm !== 30 || typeof data.fixed_phase !== 'string')
    || data.can_start_power_steps === true && (data.source !== 'ble_gear' || data.state !== 'ready'
      || data.status !== 'idle' || !data.power_range)
    || data.can_start && (data.status !== 'idle' || data.state !== 'ready'
      || data.source === 'mock' || data.target_power_w === null || !data.power_range)
    || data.status !== 'idle' && data.test_id === null) {
    throw new Error('Ungültiger Ersttest-Status.')
  }
  return data
}
