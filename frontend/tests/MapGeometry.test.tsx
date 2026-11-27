import { describe, expect, it } from 'vitest'
import { mapGeometry } from '../src/features/mapGeometry'
import { profile } from './profileFixture'

describe('map geometry', () => {
  it('keeps segments separate and ignores elevation gaps when coordinates are known', () => {
    const source = structuredClone(profile)
    source.segments[0].points[1].elevation_m = null
    source.segments[0].points[1].break_before = true
    source.segments.push({ ...source.segments[0], segment_index: 1 })
    const before = JSON.stringify(source)
    const geometry = mapGeometry(source)
    expect(geometry.segments).toHaveLength(2)
    expect(geometry.segments[0].coordinates).toEqual([[52.52, 13.4], [52.521, 13.401]])
    expect(geometry.points).toHaveLength(4)
    expect(JSON.stringify(source)).toBe(before)
  })
  it('unwraps the dateline without a line across the whole world', () => {
    const source = structuredClone(profile)
    source.segments[0].points[0].longitude_deg = 179.9
    source.segments[0].points[1].longitude_deg = -179.9
    const geometry = mapGeometry(source)
    expect(geometry.points[1][1] - geometry.points[0][1]).toBeCloseTo(0.2)
  })
  it('retains polar coordinates and explicitly selects the polar mode', () => {
    const source = structuredClone(profile)
    source.segments[0].points[0].latitude_deg = 90
    const geometry = mapGeometry(source)
    expect(geometry.polar).toBe(true)
    expect(geometry.points[0][0]).toBe(90)
  })
  it('handles empty previews', () => {
    expect(mapGeometry({ ...profile, segments: [] }).points).toEqual([])
  })
})
