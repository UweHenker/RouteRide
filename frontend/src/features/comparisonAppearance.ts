import type { TrainingSession } from '../api/sessions'

export type ComparisonState = 'ahead' | 'behind' | 'level' | 'unavailable'

export const comparisonAppearance = {
  ahead: { color: '#16a34a', label: 'Vorsprung' },
  behind: { color: '#dc2626', label: 'Rückstand' },
  level: { color: '#64748b', label: 'Gleichauf' },
  unavailable: { color: '#64748b', label: 'Vergleich nicht verfügbar' },
} satisfies Record<ComparisonState, { color: string; label: string }>

export function comparisonState(session: TrainingSession, stale: boolean): ComparisonState {
  const original = session.original.distance_m
  if (stale || session.original.status !== 'available' || original === null) return 'unavailable'
  const delta = session.distance_m - original
  return delta > 0 ? 'ahead' : delta < 0 ? 'behind' : 'level'
}
