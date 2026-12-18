import { routeMediaType } from './routes'
import type { TrainerKind } from './trainers'
import { apiFetch } from './request'
import { validRouteId } from './library'
import { validSettings, type TrainingSettings } from './settings'

export type TrainingPhase = 'disconnected' | 'connecting' | 'ready' | 'running'
  | 'paused' | 'finished' | 'fault'
export type TrainingAction = 'start' | 'pause' | 'resume' | 'stop' | 'fault'
export interface OriginalPosition {
  status: 'available' | 'missing_time' | 'invalid_time'
  distance_m: number | null
  elevation_m: number | null
  latitude_deg: number | null
  longitude_deg: number | null
  duration_s: number | null
  finished: boolean
}
export interface MapPosition {
  latitude_deg: number
  longitude_deg: number
}
export interface MockInputs { power_w: number; cadence_rpm: number }
export interface MockInputState { power_w: number | null; cadence_rpm: number | null; revision: number }
export interface TrainingSession {
  id: string
  route_name: string
  route_id: string | null
  gear: GearState
  settings: TrainingSettings
  recording_status: 'disabled' | 'not_started' | 'recording' | 'saved' | 'error'
  load: LoadState
  track_index: number
  segment_index: number
  state: TrainingPhase
  reason: string
  distance_m: number
  length_m: number
  remaining_m: number
  speed_mps: number
  elapsed_s: number
  heart_rate_bpm?: number | null
  original_power_w?: number | null
  power_w: number | null
  cadence_rpm: number | null
  sample_age_s: number | null
  sample_timeout_s: number
  elevation_m: number | null
  latitude_deg: number
  longitude_deg: number
  original: OriginalPosition
  trainer_speed_mps: number | null
  grade_pct: number | null
  applied_grade_pct: number | null
  stop_confirmed: boolean | null
  telemetry_ready: boolean
  trainer_type: TrainerKind
  mock_inputs?: MockInputState | null
  stored: false
  events: { sequence: number; phase: TrainingPhase; reason: string; monotonic_s: number | null }[]
}

const phases = ['disconnected', 'connecting', 'ready', 'running', 'paused', 'finished', 'fault']
export interface GearState {
  number: number; ratio: number; ratios: number[]; start_gear: number; revision: number
  input_source: 'ui' | 'click' | 'auto' | null; min_gear: 1; max_gear: 24
  load_strategy: LoadMode; load_effective: boolean; click_status: ClickStatus
  shift_mode: ShiftMode; cadence_band: [number, number]
}
export type ShiftMode = 'manual' | 'auto'
export type ClickStatus = 'not_integrated' | 'disconnected' | 'connecting' | 'connected' | 'incompatible' | 'lost'
export const clickStatuses: readonly ClickStatus[] = ['not_integrated', 'disconnected', 'connecting', 'connected', 'incompatible', 'lost']
export type LoadMode = 'simulation' | 'mock_gear' | 'ftms_gear'
export interface LoadState {
  mode: LoadMode; raw_torque_nm: number | null; applied_torque_nm: number | null
  target_power_w: number | null; command_gear: number | null; limited_by: string[]
  requested_power_w?: number | null
  max_torque_nm: 25 | 45; max_power_w: 300; torque_rate_nm_s: 5; hardware_validated: false
}
function validLoad(value: unknown): value is LoadState {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  return ['simulation', 'mock_gear', 'ftms_gear'].includes(String(v.mode)) && v.hardware_validated === false
    && (v.mode === 'ftms_gear'
      ? v.max_torque_nm === 45 && v.max_power_w === 300 && v.torque_rate_nm_s === 5
      : v.max_torque_nm === 25 && v.max_power_w === 300 && v.torque_rate_nm_s === 5)
    && ['raw_torque_nm', 'applied_torque_nm', 'target_power_w'].every(k => v[k] === null || (finite(v[k]) && v[k] >= 0))
    && (v.applied_torque_nm === null || (v.applied_torque_nm as number) <= (v.max_torque_nm as number) + 1e-9)
    && (v.target_power_w === null || (v.target_power_w as number) <= (v.max_power_w as number) + 1e-9)
    && (v.requested_power_w === undefined || v.requested_power_w === null || (finite(v.requested_power_w) && v.requested_power_w >= 0))
    && (v.command_gear === null || (Number.isInteger(v.command_gear) && (v.command_gear as number) >= 1 && (v.command_gear as number) <= 24))
    && Array.isArray(v.limited_by) && v.limited_by.length <= 8
    && v.limited_by.every(flag => ['starting', 'coasting', 'downhill', 'low_cadence', 'torque_limit', 'power_limit', 'rate_limit', 'safety_reduction', 'grade_limit'].includes(String(flag)))
    && (v.mode !== 'simulation' || (v.raw_torque_nm === null && v.applied_torque_nm === null && v.target_power_w === null && v.command_gear === null))
}
export type GearSelection = { direction: -1 | 1; number?: never } | { number: number; direction?: never }
export interface GearConfiguration { ratios: number[]; start_gear: number }

export function validGear(value: unknown): value is GearState {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  if (!Number.isInteger(v.number) || (v.number as number) < 1 || (v.number as number) > 24
    || !Number.isInteger(v.start_gear) || (v.start_gear as number) < 1 || (v.start_gear as number) > 24
    || !Number.isSafeInteger(v.revision) || (v.revision as number) < 0
    || v.min_gear !== 1 || v.max_gear !== 24 || !['simulation', 'mock_gear', 'ftms_gear'].includes(String(v.load_strategy))
    || typeof v.load_effective !== 'boolean' || (v.load_effective === true && v.load_strategy !== 'ftms_gear') || !clickStatuses.includes(v.click_status as ClickStatus)
    || !(v.input_source === null || v.input_source === 'ui' || v.input_source === 'click' || v.input_source === 'auto')
    || !(v.shift_mode === 'manual' || v.shift_mode === 'auto')
    || (v.shift_mode === 'auto' && v.load_strategy === 'simulation')
    || !Array.isArray(v.cadence_band) || v.cadence_band.length !== 2
    || !finite(v.cadence_band[0]) || !finite(v.cadence_band[1])
    || (v.cadence_band[0] as number) < 50 || (v.cadence_band[0] as number) >= (v.cadence_band[1] as number) || (v.cadence_band[1] as number) > 150
    || !Array.isArray(v.ratios) || v.ratios.length !== 24) return false
  return v.ratios.every((r: unknown, i: number) => finite(r) && r > 0
    && (i === 0 || (v.ratios as number[])[i - 1] < r))
    && v.ratio === v.ratios[(v.number as number) - 1]
}
function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}
function coordinate(latitude: unknown, longitude: unknown): boolean {
  return finite(latitude) && latitude >= -90 && latitude <= 90
    && finite(longitude) && longitude >= -180 && longitude < 180
}
function validOriginal(value: unknown, length: number): boolean {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  if (v.status === 'available') return finite(v.distance_m) && v.distance_m >= 0 && v.distance_m <= length
    && (v.elevation_m === null || finite(v.elevation_m))
    && coordinate(v.latitude_deg, v.longitude_deg) && finite(v.duration_s) && v.duration_s > 0
    && typeof v.finished === 'boolean'
  return ['missing_time', 'invalid_time'].includes(String(v.status)) && v.finished === false
    && ['distance_m', 'elevation_m', 'latitude_deg', 'longitude_deg', 'duration_s'].every(k => v[k] === null)
}
function validMockInputs(value: unknown): value is MockInputState {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  return Number.isSafeInteger(v.revision) && (v.revision as number) >= 0
    && ['power_w', 'cadence_rpm'].every(k => v[k] === null || (finite(v[k]) && v[k] >= 0))
}
export function validSession(value: unknown): value is TrainingSession {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return typeof v.id === 'string' && v.id.length > 0 && typeof v.route_name === 'string'
    && (v.route_id === null || validRouteId(v.route_id))
    && (v.mock_inputs === undefined || v.mock_inputs === null || (v.trainer_type === 'mock' && validMockInputs(v.mock_inputs)))
    && (v.heart_rate_bpm === undefined || v.heart_rate_bpm === null || (finite(v.heart_rate_bpm) && Number.isInteger(v.heart_rate_bpm) && v.heart_rate_bpm >= 1 && v.heart_rate_bpm <= 254))
    && (v.original_power_w === undefined || v.original_power_w === null || (finite(v.original_power_w) && v.original_power_w >= 0 && v.original_power_w <= 5000))
    && validGear(v.gear)
    && validSettings(v.settings)
    && ['disabled', 'not_started', 'recording', 'saved', 'error'].includes(String(v.recording_status))
    && validLoad(v.load) && v.load.mode === (v.gear as GearState).load_strategy
    && (v.load.mode === 'ftms_gear') === (v.trainer_type === 'ble_gear')
    && phases.includes(String(v.state)) && typeof v.reason === 'string'
    && ['mock', 'ble', 'ble_test', 'ble_simulation', 'ble_gear'].includes(String(v.trainer_type)) && v.stored === false
    && ['distance_m', 'length_m', 'remaining_m', 'speed_mps', 'elapsed_s'].every(
      key => finite(v[key]) && v[key] >= 0)
    && (v.length_m as number) > 0 && (v.distance_m as number) <= (v.length_m as number)
    && ['track_index', 'segment_index'].every(key =>
      finite(v[key]) && Number.isInteger(v[key]) && v[key] >= 0)
    && ['power_w', 'cadence_rpm', 'sample_age_s', 'trainer_speed_mps'].every(key =>
      v[key] === null || (finite(v[key]) && v[key] >= 0))
    && ['grade_pct', 'applied_grade_pct'].every(key => v[key] === null || finite(v[key]))
    && (v.elevation_m === null || finite(v.elevation_m))
    && coordinate(v.latitude_deg, v.longitude_deg)
    && validOriginal(v.original, v.length_m as number)
    && finite(v.sample_timeout_s) && v.sample_timeout_s > 0
    && (v.stop_confirmed === null || typeof v.stop_confirmed === 'boolean')
    && typeof v.telemetry_ready === 'boolean'
    && Array.isArray(v.events) && v.events.length <= 200 && v.events.every((item: unknown) => {
      if (typeof item !== 'object' || item === null) return false
      const e = item as Record<string, unknown>
      return finite(e.sequence) && Number.isInteger(e.sequence) && e.sequence >= 1
        && phases.includes(String(e.phase)) && typeof e.reason === 'string'
        && (e.monotonic_s === null || finite(e.monotonic_s))
    })
}

const TRAINER_PREPARATION_TIMEOUT_MS = 60000

async function request(path: string, signal: AbortSignal, body?: File | string, method = 'POST', timeoutMs = 30000): Promise<unknown> {
  const response = await apiFetch('/api/v1/sessions' + path, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(timeoutMs)]),
    ...(body !== undefined ? { method, body, headers: {
      'Content-Type': typeof body === 'string' ? 'application/json' : routeMediaType(body),
    } } : {}),
  })
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message
    throw new Error(typeof message === 'string' ? message : 'Trainingsanfrage fehlgeschlagen.')
  }
  return data
}

export async function currentSession(signal: AbortSignal): Promise<TrainingSession | null> {
  const data = await request('/current', signal)
  if (data === null) return null
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function prepareTraining(
  file: File, trackIndex: number, segmentIndex: number, signal: AbortSignal, trainerId?: string,
): Promise<TrainingSession> {
  const query = new URLSearchParams({ track_index: String(trackIndex), segment_index: String(segmentIndex) })
  if (trainerId) query.set('trainer_id', trainerId)
  const data = await request('?' + query.toString(), signal, file, 'POST', trainerId ? TRAINER_PREPARATION_TIMEOUT_MS : undefined)
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function prepareSavedTraining(
  routeId: string, trackIndex: number, segmentIndex: number, signal: AbortSignal, trainerId?: string,
): Promise<TrainingSession> {
  const data = await request('/from-route', signal, JSON.stringify({
    route_id: routeId, track_index: trackIndex, segment_index: segmentIndex,
    ...(trainerId ? { trainer_id: trainerId } : {}),
  }), 'POST', trainerId ? TRAINER_PREPARATION_TIMEOUT_MS : undefined)
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function trainingAction(
  id: string, action: TrainingAction, signal: AbortSignal,
): Promise<TrainingSession> {
  const data = await request('/' + encodeURIComponent(id) + '/actions', signal, JSON.stringify({ action }))
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function trainingGear(id: string, selection: GearSelection, signal: AbortSignal): Promise<TrainingSession> {
  const data = await request('/' + encodeURIComponent(id) + '/gear', signal, JSON.stringify(selection))
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}
export async function configureGearbox(id: string, config: GearConfiguration, signal: AbortSignal): Promise<TrainingSession> {
  const data = await request('/' + encodeURIComponent(id) + '/gearbox', signal, JSON.stringify(config), 'PUT')
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function configureShiftMode(id: string, mode: ShiftMode, signal: AbortSignal): Promise<TrainingSession> {
  const data = await request('/' + encodeURIComponent(id) + '/shift-mode', signal, JSON.stringify({ mode }), 'PUT')
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function configureLoadMode(id: string, mode: LoadMode, signal: AbortSignal): Promise<TrainingSession> {
  const data = await request('/' + encodeURIComponent(id) + '/load-mode', signal, JSON.stringify({ mode }), 'PUT')
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}
import { validProfile, type RouteProfileData } from './routes'


export async function trainingProfile(id: string, signal: AbortSignal): Promise<RouteProfileData> {
  const data = await request('/' + encodeURIComponent(id) + '/profile', signal)
  if (!validProfile(data) || data.segments.length !== 1) throw new Error('Ungültiges Trainingsprofil.')
  return data
}

export async function configureMockInputs(id: string, values: MockInputs, signal: AbortSignal): Promise<TrainingSession> {
  const data = await request('/' + encodeURIComponent(id) + '/mock-inputs', signal, JSON.stringify(values), 'PUT')
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}
