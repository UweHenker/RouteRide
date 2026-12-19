import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import RouteProfile from '../src/components/RouteProfile'
import { importGPX } from '../src/api/routes'
import { profile } from './profileFixture'

describe('route profile', () => {
  it('shows distance, ascent, an accessible chart and inspectable grade', () => {
    render(<RouteProfile profile={profile} />)
    expect(screen.getByText('0,10 km', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText('10 m')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Höhenprofil der importierten Strecke/ })).toBeInTheDocument()
    expect(screen.getByText(/Höhe: 101,3 m · Steigung: 10 %/)).toBeInTheDocument()
    fireEvent.change(screen.getByRole('slider', { name: 'Profilpunkt ansehen' }), { target: { value: 1 } })
    expect(screen.getByText(/Höhe: 108,8 m/)).toBeInTheDocument()
    expect(screen.queryByText(/geglättet/)).not.toBeInTheDocument() // caption removed on request
  })

  it('does not connect across a missing interval or separate segments', () => {
    const data = structuredClone(profile)
    data.segments[0].points[1].break_before = true
    data.segments.push({ ...data.segments[0], segment_index: 1 })
    const { container } = render(<RouteProfile profile={data} />)
    const paths = container.querySelectorAll('.profile-line')
    expect(paths).toHaveLength(2)
    expect(container.querySelectorAll('.profile-sample')).toHaveLength(0)
    for (const path of paths) {
      expect(path.getAttribute('d')?.match(/M/g)).toHaveLength(2)
      expect(path.getAttribute('d')).not.toContain('L')
    }
  })

  it('shows unknown heights, partial ascent and preview limits explicitly', () => {
    const data = structuredClone(profile)
    data.ascent_m = null
    data.ascent_complete = false
    data.preview_limited = true
    data.segments[0].points = data.segments[0].points.map(point => ({
      ...point, elevation_m: null, grade_pct: null,
    }))
    const { container } = render(<RouteProfile profile={data} />)
    expect(screen.getByText('Höhengewinn (Teilwert)')).toBeInTheDocument()
    expect(screen.getByText('Unbekannt')).toBeInTheDocument()
    expect(screen.getByText(/keine Höhen verfügbar/)).toBeInTheDocument()
    expect(screen.getByText(/Vorschau reduziert/)).toBeInTheDocument()
    expect(screen.getByText(/Höhe: Unbekannt · Steigung: Unbekannt/)).toBeInTheDocument()
    expect(container.querySelector('.profile-marker')).toBeNull()
  })

  it('handles empty profiles without a slider or invalid chart coordinates', () => {
    const { container } = render(<RouteProfile profile={{ ...profile, distance_m: 0, segments: [] }} />)
    expect(screen.queryByRole('slider')).not.toBeInTheDocument()
    expect(container.innerHTML).not.toMatch(/NaN|Infinity/)
  })

  it.each([
    null,
    { ...profile, distance_m: -1 },
    { ...profile, smoothing_window_m: 0 },
    { ...profile, segments: [{ ...profile.segments[0], points: [{ distance_m: 0 }] }] },
    { ...profile, segments: [{ ...profile.segments[0], points: [
      ...profile.segments[0].points, profile.segments[0].points[0],
    ] }] },
  ])('rejects malformed profile responses', async invalid => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({
      name: 'test', stored: false, track_count: 1, segment_count: 1, point_count: 2,
      warnings: [], profile: invalid,
    }) }))
    await expect(importGPX(new File(['x'], 'x.gpx'), new AbortController().signal))
      .rejects.toThrow('Ungültige Importantwort')
  })
})
