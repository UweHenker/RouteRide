import { apiFetch } from './request'
import { validRouteId } from './library'

export type TrainerKind = 'mock' | 'ble' | 'ble_test'
export const trainerLabels: Record<TrainerKind, string> = { mock: 'MockTrainer',
  ble: 'Bluetooth-Trainer · nur Messwerte', ble_test: 'Bluetooth-Testtrainer (simuliert)' }
export interface TrainerChoice { id: string; name: string; kind: 'ble' | 'ble_test' }
export async function scanTrainers(mode: 'ble' | 'ble_test', signal: AbortSignal): Promise<TrainerChoice[]> {
  const response = await apiFetch('/api/v1/trainers/scan', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]) })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data?.detail?.message === 'string'
    ? data.detail.message : 'Trainersuche fehlgeschlagen.')
  if (!Array.isArray(data?.devices) || data.devices.length > 64 || !data.devices.every((d: TrainerChoice) =>
    !!d && validRouteId(d.id) && typeof d.name === 'string' && d.name.length <= 100 && d.kind === mode)) {
    throw new Error('Ungültige Trainersuche.')
  }
  return data.devices
}
