import { apiFetch } from './request'
import { validRouteId } from './library'

// ble_simulation (SIM) was removed by ADR 0021; it remains only to label stored history.
export type TrainerKind = 'mock' | 'ble' | 'ble_test' | 'ble_simulation' | 'ble_gear'
export const trainerLabels: Record<TrainerKind, string> = { mock: 'MockTrainer',
  ble: 'Bluetooth-Trainer · nur Messwerte', ble_test: 'Bluetooth-Testtrainer (simuliert)',
  ble_simulation: 'Bluetooth · experimentelle Streckenlast (entfernt)',
  ble_gear: 'Bluetooth · virtuelle Schaltung mit Trainerlast' }
export interface TrainerChoice { id: string; name: string; kind: 'ble' | 'ble_test' | 'ble_gear' }
/** Search modes: ride sources plus the read-only „Trainer prüfen“ (ble_check). */
export type ScanMode = TrainerChoice['kind'] | 'ble_check'
export type ScanChoice<M extends ScanMode> = Omit<TrainerChoice, 'kind'> & { kind: M }
type TrainerInteraction = 'import_opened' | 'import_closed' | 'manual_selected' | 'quick_selected'
  | 'trainer_selected' | 'retry_clicked' | 'diagnostics_opened' | 'check_opened'

export function recordTrainerInteraction(action: TrainerInteraction, mode?: TrainerKind) {
  void apiFetch('/api/v1/trainers/interaction', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, mode }), signal: AbortSignal.timeout(3000),
  }).catch(() => { /* Keep the interaction usable if diagnostics are unavailable. */ })
}

export async function scanTrainers<M extends ScanMode>(mode: M, signal: AbortSignal): Promise<ScanChoice<M>[]> {
  const response = await apiFetch('/api/v1/trainers/scan', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]) })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data?.detail?.message === 'string'
    ? data.detail.message : 'Trainersuche fehlgeschlagen.')
  if (!Array.isArray(data?.devices) || data.devices.length > 64 || !data.devices.every((d: ScanChoice<M>) =>
    !!d && validRouteId(d.id) && typeof d.name === 'string' && d.name.length <= 100 && d.kind === mode)) {
    throw new Error('Ungültige Trainersuche.')
  }
  return data.devices
}

export async function preferredTrainer(signal: AbortSignal): Promise<string | null> {
  const response = await apiFetch('/api/v1/trainers', {
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
  })
  if (!response.ok) return null
  const data = await response.json()
  return data?.bluetooth_enabled === true && typeof data.preferred_trainer === 'string'
    ? data.preferred_trainer : null
}
