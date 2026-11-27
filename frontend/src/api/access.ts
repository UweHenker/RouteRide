import { apiFetch } from './request'

export interface AccessStatus {
  mode: 'local' | 'lan'
  authenticated: boolean
  can_control: boolean
  controller_present: boolean
  lease_remaining_s: number
  csrf_token: string | null
}
export async function accessRequest(signal: AbortSignal, action?: 'login' | 'control'
  | 'control/renew' | 'control/release' | 'logout', code?: string): Promise<AccessStatus> {
  const response = await apiFetch('/api/v1/access' + (action ? '/' + action : ''), {
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    ...(action ? { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(action === 'login' ? { code } : {}) } : {}),
  })
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message
    throw new Error(typeof message === 'string' ? message : 'Zugriff nicht möglich.')
  }
  if (typeof data !== 'object' || data === null) throw new Error('Ungültige Zugriffsantwort.')
  const v = data as Record<string, unknown>
  if (!['local', 'lan'].includes(String(v.mode))
    || ['authenticated', 'can_control', 'controller_present'].some(k => typeof v[k] !== 'boolean')
    || typeof v.lease_remaining_s !== 'number' || !Number.isFinite(v.lease_remaining_s) || v.lease_remaining_s < 0
    || !(v.csrf_token === null || (typeof v.csrf_token === 'string' && v.csrf_token.length >= 32))
    || (v.can_control && !v.authenticated)
    || (v.mode === 'lan' && v.authenticated && v.csrf_token === null)) throw new Error('Ungültige Zugriffsantwort.')
  return data as AccessStatus
}
