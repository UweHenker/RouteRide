import { apiFetch } from './request'
import { clickStatuses, type ClickStatus } from './sessions'

export interface ClickState { status: ClickStatus; parts: number; battery_pct: number | null; shifts: number; minus_refresh: boolean }

function valid(v: unknown): v is ClickState {
  if (!v || typeof v !== 'object') return false
  const c = v as Record<string, unknown>
  return clickStatuses.includes(c.status as ClickStatus)
    && Number.isInteger(c.parts) && (c.parts as number) >= 0 && (c.parts as number) <= 2
    && (c.battery_pct === null || (Number.isInteger(c.battery_pct) && (c.battery_pct as number) >= 0 && (c.battery_pct as number) <= 100))
    && Number.isSafeInteger(c.shifts) && (c.shifts as number) >= 0
    && typeof c.minus_refresh === 'boolean'
}

async function read(response: Response, fallback: string): Promise<ClickState> {
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data?.detail?.message === 'string' ? data.detail.message : fallback)
  if (!valid(data)) throw new Error('Ungültiger Zwift-Click-Zustand.')
  return data
}

export async function getClick(signal?: AbortSignal): Promise<ClickState> {
  return read(await apiFetch('/api/v1/click', { signal }), 'Zwift-Click-Zustand nicht erreichbar.')
}

/** Searches about 8 s, connects both parts and sends the RideOn greeting once per part. */
export async function connectClick(): Promise<ClickState> {
  return read(await apiFetch('/api/v1/click/connect', { method: 'POST', signal: AbortSignal.timeout(70000) }),
    'Zwift Click konnte nicht verbunden werden.')
}

export async function disconnectClick(): Promise<ClickState> {
  return read(await apiFetch('/api/v1/click/disconnect', { method: 'POST' }), 'Zwift Click konnte nicht getrennt werden.')
}

/** ADR 0047: periodic restart of the "−" part, off by default. */
export async function setMinusRefresh(enabled: boolean): Promise<ClickState> {
  return read(await apiFetch('/api/v1/click/minus-refresh', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }),
  }), 'Einstellung für den Zwift Click konnte nicht gespeichert werden.')
}
