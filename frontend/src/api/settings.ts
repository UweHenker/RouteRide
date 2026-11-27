import { apiFetch } from './request'

export interface TrainingSettings {
  rider_mass_kg: number; bike_mass_kg: number; total_mass_kg: number
  crr: number; grade_factor: number; revision: number
}
export const settingBounds = { rider_mass_kg: [20, 400], bike_mass_kg: [1, 100], crr: [0, 0.02], grade_factor: [0, 2] } as const
export function validSettings(value: unknown): value is TrainingSettings {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  return Object.entries(settingBounds).every(([k, [low, high]]) =>
    typeof v[k] === 'number' && Number.isFinite(v[k]) && v[k] >= low && v[k] <= high)
    && typeof v.total_mass_kg === 'number' && Number.isFinite(v.total_mass_kg)
    && v.total_mass_kg === (v.rider_mass_kg as number) + (v.bike_mass_kg as number)
    && Number.isSafeInteger(v.revision) && (v.revision as number) >= 0
}
export async function settingsRequest(signal: AbortSignal, settings?: Omit<TrainingSettings, 'total_mass_kg'>): Promise<TrainingSettings> {
  const response = await apiFetch('/api/v1/settings', {
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    ...(settings ? { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      rider_mass_kg: settings.rider_mass_kg, bike_mass_kg: settings.bike_mass_kg,
      crr: settings.crr, grade_factor: settings.grade_factor, expected_revision: settings.revision,
    }) } : {}),
  })
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message
    throw new Error(typeof message === 'string' ? message : 'Trainingseinstellungen nicht verfügbar.')
  }
  if (!validSettings(data)) throw new Error('Ungültige Trainingseinstellungen.')
  return data
}
