import { routeMediaType } from './routes'
import { apiFetch } from './request'
import { MAX_GPX_BYTES, validProfile, type RouteProfileData } from './routes'

export interface SavedRoute {
  id: string
  name: string
  track_count: number
  segment_count: number
  point_count: number
  distance_m: number
  ascent_m: number | null
  ascent_complete: boolean
  created_at: string
  byte_size: number
}
export interface RoutePage { routes: SavedRoute[]; next_offset: number | null }
export interface RouteDetail {
  route: SavedRoute
  profile: RouteProfileData
  warnings: { code: string; message: string; count: number }[]
}
export const validRouteId = (value: unknown): value is string =>
  typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
const nonnegative = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0
function validRoute(value: unknown): value is SavedRoute {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return validRouteId(v.id) && typeof v.name === 'string' && v.name.length <= 200
    && ['track_count', 'segment_count', 'point_count'].every(k => nonnegative(v[k]) && Number.isInteger(v[k]))
    && nonnegative(v.distance_m) && (v.ascent_m === null || nonnegative(v.ascent_m))
    && typeof v.ascent_complete === 'boolean'
    && typeof v.created_at === 'string' && Number.isFinite(Date.parse(v.created_at))
    && nonnegative(v.byte_size) && Number.isInteger(v.byte_size) && v.byte_size > 0 && v.byte_size <= MAX_GPX_BYTES
}
async function request(path: string, signal: AbortSignal, method = 'GET', body?: File): Promise<unknown> {
  const response = await apiFetch('/api/v1/routes' + path, {
    method, signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    ...(body ? { body, headers: { 'Content-Type': routeMediaType(body) } } : {}),
  })
  if (response.ok && response.status === 204) return null
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message
    throw new Error(typeof message === 'string' ? message : 'Streckenbibliothek nicht erreichbar.')
  }
  return data
}
export async function listRoutes(offset: number, signal: AbortSignal): Promise<RoutePage> {
  const data = await request('?limit=25&offset=' + offset, signal) as Partial<RoutePage> | null
  if (!data || !Array.isArray(data.routes) || data.routes.length > 25 || !data.routes.every(validRoute)
    || !(data.next_offset === null || (nonnegative(data.next_offset)
      && Number.isInteger(data.next_offset) && data.next_offset > offset))) throw new Error('Ungültige Bibliotheksantwort.')
  return data as RoutePage
}
export async function saveRoute(file: File, signal: AbortSignal): Promise<{ route: SavedRoute; created: boolean }> {
  if (file.size > MAX_GPX_BYTES) throw new Error('Die Streckendatei darf höchstens 20 MiB groß sein.')
  const data = await request('/saved', signal, 'POST', file) as { route?: unknown; created?: unknown } | null
  if (!data || !validRoute(data.route) || typeof data.created !== 'boolean') throw new Error('Ungültige Speicherantwort.')
  return { route: data.route, created: data.created }
}
export async function loadRoute(id: string, signal: AbortSignal): Promise<RouteDetail> {
  const data = await request('/' + encodeURIComponent(id), signal) as Partial<RouteDetail> | null
  if (!data || !validRoute(data.route) || data.route.id !== id || !validProfile(data.profile)
    || !Array.isArray(data.warnings) || data.warnings.some(w => !w || typeof w.code !== 'string'
      || typeof w.message !== 'string' || !nonnegative(w.count) || !Number.isInteger(w.count))) {
    throw new Error('Ungültige Streckenantwort.')
  }
  return data as RouteDetail
}
export async function deleteRoute(id: string, signal: AbortSignal): Promise<void> {
  await request('/' + encodeURIComponent(id), signal, 'DELETE')
}
