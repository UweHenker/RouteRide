import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { profilePath } from '../src/features/profilePath'
import ElevationProfile from '../src/components/ElevationProfile'
import { profile } from './profileFixture'

describe('continuous elevation curve', () => {
  it('draws a smooth path without sample dots and keeps the training marker', () => {
    const original = structuredClone(profile)
    const { container } = render(<ElevationProfile profile={profile} live
      position={{ distance_m: 10, elevation_m: 102 }} />)
    expect(container.querySelectorAll('.profile-sample')).toHaveLength(0)
    expect(container.querySelector('.profile-line')?.getAttribute('d')).toContain('C')
    expect(container.querySelectorAll('.live-profile-marker')).toHaveLength(1)
    expect(profile).toEqual(original)
  })
  it('keeps gaps and explicit breaks separate, including isolated points', () => {
    const path = profilePath([
      { x: 0, y: 10, breakBefore: false }, { x: 1, y: null, breakBefore: false },
      { x: 2, y: 20, breakBefore: false }, { x: 3, y: 30, breakBefore: false },
      { x: 4, y: 40, breakBefore: true },
    ])
    expect(path.match(/M/g)).toHaveLength(3)
    expect(path.match(/C/g)).toHaveLength(1)
    expect(profilePath([])).toBe('')
    expect(path).not.toMatch(/NaN|Infinity/)
  })
  it.each([[0, 100, 101, 300], [300, 5, 4, 0], [0, 100, 0, 100], [5, 5, 5, 5]])(
    'keeps all Bezier controls between measured heights: %s', (...heights) => {
      const xs = [0, 1, 10, 100]
      const path = profilePath(heights.map((y, i) => ({ x: xs[i], y, breakBefore: false })))
      const curves = path.split(' C').slice(1)
      expect(curves).toHaveLength(3)
      curves.forEach((curve, i) => {
        const coords = curve.split(/[ ,]/).map(Number)
        for (const y of [coords[1], coords[3], coords[5]]) {
          expect(y).toBeGreaterThanOrEqual(Math.min(heights[i], heights[i + 1]))
          expect(y).toBeLessThanOrEqual(Math.max(heights[i], heights[i + 1]))
        }
      })
    },
  )
})
