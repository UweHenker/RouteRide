import { apiFetch } from './request'
export interface ProfilePoint {
  latitude_deg: number
  longitude_deg: number
  distance_m: number
  elevation_m: number | null
  grade_pct: number | null
  break_before: boolean
}

export interface ProfileSegment {
  track_index: number
  segment_index: number
  offset_m: number
  distance_m: number
  points: ProfilePoint[]
}

/** Tight curve of the prepared route, distances from its start (#259). */
export interface TightCurve { start_m: number; apex_m: number; end_m: number }
// 5 m steps on a route of a few hundred kilometres never give more.
const MAX_TIGHT_CURVES = 20_000

function validCurves(value: unknown, length: number): boolean {
  if (!Array.isArray(value) || value.length > MAX_TIGHT_CURVES) return false
  let previous = 0
  return value.every((item: unknown) => {
    if (typeof item !== 'object' || item === null) return false
    const c = item as Record<string, unknown>
    if (!finite(c.start_m) || !finite(c.apex_m) || !finite(c.end_m) || c.start_m < previous
      || c.apex_m < c.start_m || c.end_m < c.apex_m || c.end_m > length + 5) return false
    previous = c.start_m
    return true
  })
}

export interface RouteProfileData {
  distance_m: number
  ascent_m: number | null
  ascent_complete: boolean
  smoothing_window_m: number
  preview_limited: boolean
  segments: ProfileSegment[]
  /** Only in the profile of a prepared ride. */
  tight_curves?: TightCurve[]
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

export function validProfile(value: unknown): value is RouteProfileData {
  if (typeof value !== 'object' || value === null) return false
  const p = value as Record<string, unknown>
  if (!finite(p.distance_m) || p.distance_m < 0
    || !(p.ascent_m === null || (finite(p.ascent_m) && p.ascent_m >= 0))
    || typeof p.ascent_complete !== 'boolean' || typeof p.preview_limited !== 'boolean'
    || !finite(p.smoothing_window_m) || p.smoothing_window_m <= 0
    || !Array.isArray(p.segments) || p.segments.length > 100
    || !(p.tight_curves === undefined || validCurves(p.tight_curves, p.distance_m))) return false
  let count = 0
  return p.segments.every((segment: unknown) => {
    if (typeof segment !== 'object' || segment === null) return false
    const s = segment as Record<string, unknown>
    if (!finite(s.track_index) || !Number.isInteger(s.track_index) || s.track_index < 0
      || !finite(s.segment_index) || !Number.isInteger(s.segment_index) || s.segment_index < 0
      || !finite(s.offset_m) || s.offset_m < 0 || !finite(s.distance_m) || s.distance_m < 0
      || !Array.isArray(s.points)) return false
    count += s.points.length
    let previous = -1
    return count <= 2000 && s.points.every((point: unknown) => {
      if (typeof point !== 'object' || point === null) return false
      const v = point as Record<string, unknown>
      if (!finite(v.distance_m) || v.distance_m < 0 || v.distance_m <= previous
        || !finite(v.latitude_deg) || v.latitude_deg < -90 || v.latitude_deg > 90
        || !finite(v.longitude_deg) || v.longitude_deg < -180 || v.longitude_deg >= 180
        || v.distance_m > (s.distance_m as number)
        || !(v.elevation_m === null || finite(v.elevation_m))
        || !(v.grade_pct === null || finite(v.grade_pct))
        || typeof v.break_before !== 'boolean') return false
      previous = v.distance_m
      return true
    })
  })
}

export const routeMediaType = (file: File) => /\.fit$/i.test(file.name)
  ? 'application/vnd.ant.fit' : 'application/gpx+xml'

export const MAX_GPX_BYTES = 20 * 1024 * 1024

export interface ImportResult {
  name: string
  track_count: number
  segment_count: number
  point_count: number
  warnings: { code: string; message: string; count: number }[]
  profile: RouteProfileData
  stored: false
}

export async function importGPX(file: File, signal: AbortSignal): Promise<ImportResult> {
  if (file.size > MAX_GPX_BYTES) throw new Error('Die Streckendatei darf höchstens 20 MiB groß sein.')
  const response = await apiFetch('/api/v1/routes', {
    method: 'POST', headers: { 'Content-Type': routeMediaType(file) }, body: file,
    signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
  })
  const data: unknown = await response.json()
  if (!response.ok) {
    const detail = (data as { detail?: { message?: unknown } })?.detail
    throw new Error(typeof detail?.message === 'string'
      ? detail.message : 'Die Streckendatei konnte nicht eingelesen werden.')
  }
  if (typeof data !== 'object' || data === null) throw new Error('Ungültige Importantwort.')
  const result = data as Record<string, unknown>
  if (typeof result.name !== 'string' || result.stored !== false
    || ['track_count', 'segment_count', 'point_count'].some(key =>
      typeof result[key] !== 'number' || !Number.isInteger(result[key]) || result[key] < 0)
    || !validProfile(result.profile)
    || !Array.isArray(result.warnings)
    || result.warnings.some(item => typeof item !== 'object' || item === null
      || typeof item.code !== 'string' || typeof item.message !== 'string'
      || !Number.isInteger(item.count) || item.count < 0)) {
    throw new Error('Ungültige Importantwort.')
  }
  return data as ImportResult
}
