import { apiFetch } from './request'
import { validRouteId } from './library'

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
export interface TrainingSession {
  id: string
  route_name: string
  route_id: string | null
  track_index: number
  segment_index: number
  state: TrainingPhase
  reason: string
  distance_m: number
  length_m: number
  remaining_m: number
  speed_mps: number
  elapsed_s: number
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
  trainer_type: 'mock'
  stored: false
  events: { sequence: number; phase: TrainingPhase; reason: string; monotonic_s: number | null }[]
}

const phases = ['disconnected', 'connecting', 'ready', 'running', 'paused', 'finished', 'fault']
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
export function validSession(value: unknown): value is TrainingSession {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return typeof v.id === 'string' && v.id.length > 0 && typeof v.route_name === 'string'
    && (v.route_id === null || validRouteId(v.route_id))
    && phases.includes(String(v.state)) && typeof v.reason === 'string'
    && v.trainer_type === 'mock' && v.stored === false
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

async function request(path: string, signal: AbortSignal, body?: File | string): Promise<unknown> {
  const response = await apiFetch('/api/v1/sessions' + path, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    ...(body !== undefined ? { method: 'POST', body, headers: {
      'Content-Type': typeof body === 'string' ? 'application/json' : 'application/gpx+xml',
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
  file: File, trackIndex: number, segmentIndex: number, signal: AbortSignal,
): Promise<TrainingSession> {
  const query = new URLSearchParams({ track_index: String(trackIndex), segment_index: String(segmentIndex) })
  const data = await request('?' + query.toString(), signal, file)
  if (!validSession(data)) throw new Error('Ungültiger Trainingszustand.')
  return data
}

export async function prepareSavedTraining(
  routeId: string, trackIndex: number, segmentIndex: number, signal: AbortSignal,
): Promise<TrainingSession> {
  const data = await request('/from-route', signal, JSON.stringify({
    route_id: routeId, track_index: trackIndex, segment_index: segmentIndex,
  }))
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
import { validProfile, type RouteProfileData } from './routes'


export async function trainingProfile(id: string, signal: AbortSignal): Promise<RouteProfileData> {
  const data = await request('/' + encodeURIComponent(id) + '/profile', signal)
  if (!validProfile(data) || data.segments.length !== 1) throw new Error('Ungültiges Trainingsprofil.')
  return data
}
