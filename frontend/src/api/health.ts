import { apiFetch } from './request'
export async function checkHealth(signal: AbortSignal): Promise<void> {
  const response = await apiFetch('/api/v1/health', { signal })
  if (!response.ok) throw new Error('Health request failed')
  const data: unknown = await response.json()
  if (typeof data !== 'object' || data === null || !('status' in data) || data.status !== 'ok') {
    throw new Error('Invalid health response')
  }
}
