import type { TrainerKind } from './trainers'
import { apiFetch } from './request'
import { validRouteId } from './library'
import { validSettings, type TrainingSettings } from './settings'

export type HistoryStatus = 'active' | 'completed' | 'stopped' | 'fault' | 'interrupted' | 'recording_error'
export interface HistorySession {
  id: string; route_name: string; route_id: string | null; track_index: number; segment_index: number
  length_m: number; trainer_type: TrainerKind; settings: TrainingSettings
  gearbox: { ratios: number[]; start_gear: number }; load_mode: 'simulation' | 'mock_gear' | 'ftms_gear'
  started_at: string; updated_at: string; ended_at: string | null; status: HistoryStatus; reason: string
  elapsed_s: number; distance_m: number; last_sequence: number
  /** ADR 0048: start position of a continued ride on the whole route segment. */
  start_offset_m?: number
}
/** ADR 0048: end position of the last ride on its saved route. */
export interface ResumePoint {
  history_id: string; route_id: string; route_name: string; track_index: number; segment_index: number
  position_m: number; route_length_m: number; remaining_m: number
}
export interface HistorySample {
  sequence: number; recorded_at: string; kind: 'state' | 'telemetry'; state: string; reason: string
  elapsed_s: number; distance_m: number; power_w: number | null; cadence_rpm: number | null
  heart_rate_bpm?: number | null
  virtual_speed_mps: number | null; trainer_speed_mps: number | null; grade_pct: number | null
  elevation_m: number | null; gear: number; gear_ratio: number; applied_grade_pct: number | null
  target_torque_nm: number | null; target_power_w: number | null
}
export interface HistoryPage { sessions: HistorySession[]; next_offset: number | null; recording_error: boolean }
export interface HistoryDetail { session: HistorySession; preview: HistorySample[]; preview_reduced: boolean }
const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)
const positive = (v: unknown): v is number => finite(v) && v >= 0
const integer = (v: unknown): v is number => positive(v) && Number.isSafeInteger(v)
const date = (v: unknown): v is string => typeof v === 'string' && v.length < 50 && v.endsWith('+00:00') && Number.isFinite(Date.parse(v))
const statuses = ['active', 'completed', 'stopped', 'fault', 'interrupted', 'recording_error']
export function validHistory(value: unknown): value is HistorySession {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  const g = v.gearbox as HistorySession['gearbox'] | undefined
  return validRouteId(v.id) && (v.route_id === null || validRouteId(v.route_id))
    && typeof v.route_name === 'string' && v.route_name.length <= 200 && ['mock', 'ble', 'ble_test', 'ble_simulation', 'ble_gear'].includes(String(v.trainer_type))
    && integer(v.track_index) && integer(v.segment_index) && positive(v.length_m)
    && validSettings(v.settings) && !!g && Array.isArray(g.ratios) && (g.ratios.length === 24 || g.ratios.length === 30)
    && g.ratios.every((r, i, all) => positive(r) && r > 0 && (i === 0 || r >= all[i - 1]))
    && integer(g.start_gear) && g.start_gear >= 1 && g.start_gear <= g.ratios.length
    && ['simulation', 'mock_gear', 'ftms_gear'].includes(String(v.load_mode)) && statuses.includes(String(v.status))
    && typeof v.reason === 'string' && v.reason.length <= 100 && date(v.started_at) && date(v.updated_at)
    && (v.ended_at === null || date(v.ended_at)) && (v.status !== 'active' || v.ended_at === null)
    && positive(v.elapsed_s) && positive(v.distance_m) && integer(v.last_sequence)
    && v.last_sequence > 0 && v.last_sequence <= 100000
    && (v.start_offset_m === undefined || positive(v.start_offset_m))
}
export function validResume(value: unknown): value is ResumePoint {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  return validRouteId(v.history_id) && validRouteId(v.route_id)
    && typeof v.route_name === 'string' && v.route_name.length <= 200
    && integer(v.track_index) && integer(v.segment_index)
    && positive(v.position_m) && positive(v.route_length_m) && positive(v.remaining_m)
    && v.position_m < v.route_length_m && Math.abs(v.route_length_m - v.position_m - v.remaining_m) < 0.01
}
function validSample(value: unknown): value is HistorySample {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  return integer(v.sequence) && v.sequence > 0 && date(v.recorded_at)
    && ['state', 'telemetry'].includes(String(v.kind))
    && ['running', 'paused', 'finished', 'fault', 'disconnected'].includes(String(v.state))
    && typeof v.reason === 'string' && positive(v.elapsed_s) && positive(v.distance_m)
    && ['power_w', 'cadence_rpm', 'virtual_speed_mps', 'trainer_speed_mps', 'target_torque_nm', 'target_power_w']
      .every(k => v[k] === null || positive(v[k]))
    && ['grade_pct', 'elevation_m', 'applied_grade_pct'].every(k => v[k] === null || finite(v[k]))
    && (v.heart_rate_bpm === undefined || v.heart_rate_bpm === null || (integer(v.heart_rate_bpm) && v.heart_rate_bpm >= 1 && v.heart_rate_bpm <= 254))
    && integer(v.gear) && v.gear >= 1 && v.gear <= 30 && positive(v.gear_ratio) && v.gear_ratio > 0
}
async function request(path: string, signal: AbortSignal): Promise<unknown> {
  const response = await apiFetch('/api/v1/history' + path, { signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]) })
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message
    throw new Error(typeof message === 'string' ? message : 'Trainingshistorie nicht erreichbar.')
  }
  return data
}
export async function listHistory(offset: number, signal: AbortSignal): Promise<HistoryPage> {
  const data = await request('?limit=25&offset=' + offset, signal) as Partial<HistoryPage> | null
  if (!data || !Array.isArray(data.sessions) || data.sessions.length > 25 || !data.sessions.every(validHistory)
    || typeof data.recording_error !== 'boolean' || !(data.next_offset === null || (integer(data.next_offset)
      && data.next_offset > offset))) throw new Error('Ungültige Historienantwort.')
  return data as HistoryPage
}
export async function loadHistory(id: string, signal: AbortSignal): Promise<HistoryDetail> {
  const data = await request('/' + encodeURIComponent(id), signal) as Partial<HistoryDetail> | null
  if (!data || !validHistory(data.session) || data.session.id !== id || typeof data.preview_reduced !== 'boolean'
    || !Array.isArray(data.preview) || data.preview.length > 1000 || !data.preview.every(validSample)
    || data.preview.some((s, i, all) => s.sequence > data.session!.last_sequence || (i > 0
      && (s.sequence <= all[i - 1].sequence || s.elapsed_s < all[i - 1].elapsed_s)))) throw new Error('Ungültige Trainingsdetails.')
  return data as HistoryDetail
}

/** ADR 0048: where the last ride ended, or null if there is nothing to continue. */
export async function lastRideResume(signal: AbortSignal): Promise<ResumePoint | null> {
  const data = await request('/resume', signal)
  if (data !== null && !validResume(data)) throw new Error('Ungültige Fortsetzungsposition.')
  return data
}
