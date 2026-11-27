import type { TrainingSession } from '../api/sessions'

export type ComparisonState = 'ahead' | 'behind' | 'level' | 'unavailable'

export const comparisonAppearance = {
  ahead: { color: '#15803d', label: 'Vorsprung' },
  behind: { color: '#b91c1c', label: 'Rückstand' },
  level: { color: '#555555', label: 'Gleichauf' },
  unavailable: { color: '#555555', label: 'Vergleich nicht verfügbar' },
} satisfies Record<ComparisonState, { color: string; label: string }>

export function comparisonState(session: TrainingSession, stale: boolean): ComparisonState {
  const original = session.original.distance_m
  if (stale || session.original.status !== 'available' || original === null) return 'unavailable'
  const delta = session.distance_m - original
  return delta > 0 ? 'ahead' : delta < 0 ? 'behind' : 'level'
}
