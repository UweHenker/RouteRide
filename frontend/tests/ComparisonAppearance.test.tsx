import { describe, expect, it } from 'vitest'
import { comparisonState } from '../src/features/comparisonAppearance'
import { recordedSession } from './trainingFixture'

describe('original ride comparison appearance', () => {
  it.each([[41, 'ahead'], [39, 'behind'], [40, 'level']] as const)(
    'compares progress %s with the original distance at the same active time', (distance_m, expected) => {
      expect(comparisonState({ ...recordedSession, distance_m }, false)).toBe(expected)
    })
  it.each(['missing_time', 'invalid_time'] as const)('keeps %s neutral', status => {
    expect(comparisonState({ ...recordedSession, original: { ...recordedSession.original, status } }, false)).toBe('unavailable')
  })
  it('keeps stale or unavailable distances neutral', () => {
    expect(comparisonState(recordedSession, true)).toBe('unavailable')
    expect(comparisonState({ ...recordedSession, original: { ...recordedSession.original, distance_m: null } }, false)).toBe('unavailable')
  })
})
