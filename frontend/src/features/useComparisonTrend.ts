import { useState } from 'react'
import type { TrainingSession } from '../api/sessions'

type Trend = 'improving' | 'worsening' | 'steady' | 'unavailable'
type Sample = { id: string; elapsed_s: number; delta_m: number }
type History = { sample: Sample | null; trend: Trend }
// Ignore floating-point subtraction noise, not meaningful changes in distance.
const ROUNDING_EPSILON_M = 1e-6
const empty: History = { sample: null, trend: 'unavailable' }

function advance(history: History, session: TrainingSession | null | undefined, stale: boolean): History {
  if (stale || !session || session.state !== 'running' || session.original.status !== 'available'
    || session.original.distance_m === null) return history.sample ? empty : history
  const sample: Sample = { id: session.id, elapsed_s: session.elapsed_s,
    delta_m: session.distance_m - session.original.distance_m }
  const previous = history.sample
  if (!previous || previous.id !== sample.id || sample.elapsed_s < previous.elapsed_s) {
    return { sample, trend: 'unavailable' }
  }
  // Heartbeats, gear changes and local timer renders are not new progress samples.
  if (sample.elapsed_s === previous.elapsed_s) return history
  const change_m = sample.delta_m - previous.delta_m
  return { sample, trend: Math.abs(change_m) <= ROUNDING_EPSILON_M ? 'steady'
    : change_m > 0 ? 'improving' : 'worsening' }
}

export default function useComparisonTrend(session: TrainingSession | null | undefined, stale: boolean) {
  const [history, setHistory] = useState<History>(empty)
  const next = advance(history, session, stale)
  // Guarded adjustment of this component's own state keeps the trend aligned with
  // its current snapshot, including resets, before React commits the display.
  if (next !== history) setHistory(next)
  return next.trend
}

export const trendAppearance = {
  improving: { arrow: '↑', color: '#15803d', label: 'Du gewinnst gegenüber der Originalfahrt' },
  worsening: { arrow: '↓', color: '#b91c1c', label: 'Du verlierst gegenüber der Originalfahrt' },
  steady: { arrow: '→', color: '#555555', label: 'Abstand unverändert' },
  unavailable: { arrow: '—', color: '#555555', label: 'Trend noch nicht verfügbar' },
} satisfies Record<Trend, { arrow: string; color: string; label: string }>
