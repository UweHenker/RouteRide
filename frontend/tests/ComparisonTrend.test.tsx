import { renderHook } from '@testing-library/react'
import { StrictMode, type PropsWithChildren } from 'react'
import { describe, expect, it } from 'vitest'
import useComparisonTrend from '../src/features/useComparisonTrend'
import type { TrainingSession } from '../src/api/sessions'
import { recordedSession } from './trainingFixture'

function sample(delta: number, elapsed_s = 10): TrainingSession {
  return { ...recordedSession, elapsed_s, distance_m: 40 + delta, remaining_m: 60 - delta }
}
function strict({ children }: PropsWithChildren) { return <StrictMode>{children}</StrictMode> }

describe('comparison trend', () => {
  it.each([
    [-20, -10, 'improving'], [-10, -20, 'worsening'],
    [10, 20, 'improving'], [20, 10, 'worsening'],
    [-10, 10, 'improving'], [10, -10, 'worsening'],
    [-10, 0, 'improving'], [10, 0, 'worsening'],
    [0, 10, 'improving'], [0, -10, 'worsening'],
    [10, 10, 'steady'], [-10, -10, 'steady'], [0, 0, 'steady'],
    [10, 10 + 1e-8, 'steady'],
  ] as const)('compares signed gap %s → %s as %s', (before, after, expected) => {
    const { result, rerender } = renderHook(({ session }) => useComparisonTrend(session, false), {
      initialProps: { session: sample(before) }, wrapper: strict,
    })
    expect(result.current).toBe('unavailable')
    rerender({ session: sample(after, 11) })
    expect(result.current).toBe(expected)
  })

  it('keeps the trend on duplicate frames and renders, then detects unchanged progress', () => {
    const { result, rerender } = renderHook(({ session }) => useComparisonTrend(session, false), {
      initialProps: { session: sample(-20) },
    })
    rerender({ session: sample(-10, 11) })
    expect(result.current).toBe('improving')
    rerender({ session: { ...sample(-10, 11), sample_age_s: 1 } })
    rerender({ session: sample(-10, 11) })
    expect(result.current).toBe('improving')
    rerender({ session: sample(-10, 12) })
    expect(result.current).toBe('steady')
  })

  it.each(['paused', 'finished', 'fault', 'ready', 'disconnected', 'connecting'] as const)(
    'clears a trend during %s and starts fresh on resume', state => {
      const { result, rerender } = renderHook(({ session }) => useComparisonTrend(session, false), {
        initialProps: { session: sample(-20) },
      })
      rerender({ session: sample(-10, 11) })
      expect(result.current).toBe('improving')
      rerender({ session: { ...sample(-10, 11), state } })
      expect(result.current).toBe('unavailable')
      rerender({ session: sample(-5, 12) })
      expect(result.current).toBe('unavailable')
      rerender({ session: sample(-4, 13) })
      expect(result.current).toBe('improving')
    })

  it('resets on stale data, missing comparison, session switch and backwards time', () => {
    type Props = { session: TrainingSession | null | undefined; stale: boolean }
    const { result, rerender } = renderHook(({ session, stale }: Props) => useComparisonTrend(session, stale), {
      initialProps: { session: sample(10), stale: false } as Props,
    })
    rerender({ session: sample(20, 11), stale: false })
    expect(result.current).toBe('improving')
    rerender({ session: sample(20, 11), stale: true })
    expect(result.current).toBe('unavailable')
    rerender({ session: sample(30, 12), stale: false })
    expect(result.current).toBe('unavailable')
    rerender({ session: sample(20, 13), stale: false })
    expect(result.current).toBe('worsening')
    for (const status of ['missing_time', 'invalid_time'] as const) {
      rerender({ session: { ...sample(10, 14), original: { ...recordedSession.original, status, distance_m: null } }, stale: false })
      expect(result.current).toBe('unavailable')
      rerender({ session: sample(10, 15), stale: false })
      expect(result.current).toBe('unavailable')
      rerender({ session: sample(20, 16), stale: false })
      expect(result.current).toBe('improving')
    }
    rerender({ session: { ...sample(-10, 20), id: 'new-session' }, stale: false })
    expect(result.current).toBe('unavailable')
    rerender({ session: { ...sample(-5, 21), id: 'new-session' }, stale: false })
    expect(result.current).toBe('improving')
    rerender({ session: { ...sample(-15, 19), id: 'new-session' }, stale: false })
    expect(result.current).toBe('unavailable')
    rerender({ session: null, stale: false })
    expect(result.current).toBe('unavailable')
    rerender({ session: undefined, stale: false })
    expect(result.current).toBe('unavailable')
  })
})
