import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import RouteMap from '../src/components/RouteMap'
import { profile } from './profileFixture'

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
})
afterEach(() => { vi.restoreAllMocks() })

describe('route map', () => {
  it('shows local route, start, finish and selected marker without a tile request', () => {
    const { container } = render(<RouteMap profile={profile} selected={0} />)
    expect(screen.getByRole('region', { name: 'Streckenkarte' })).toBeInTheDocument()
    expect(container.querySelectorAll('.route-map-line')).toHaveLength(1)
    expect(container.querySelectorAll('.route-map-start')).toHaveLength(1)
    expect(container.querySelectorAll('.route-map-finish')).toHaveLength(1)
    expect(container.querySelectorAll('.route-map-selected')).toHaveLength(1)
    expect(container.querySelectorAll('img.leaflet-tile')).toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Gesamte Strecke' })).toBeEnabled()
  })
  it('moves the selected marker with the profile point', async () => {
    const { container, rerender } = render(<RouteMap profile={profile} selected={0} />)
    const before = container.querySelector('.route-map-selected')?.getAttribute('d')
    rerender(<RouteMap profile={profile} selected={1} />)
    await waitFor(() => expect(container.querySelector('.route-map-selected')?.getAttribute('d'))
      .not.toBe(before))
  })
  it('requires a click for tiles, shows attribution and resets permission on new geometry', () => {
    const { container, rerender } = render(<RouteMap profile={profile} selected={0} />)
    fireEvent.click(screen.getByRole('button', { name: 'OpenStreetMap laden' }))
    expect(container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'OpenStreetMap' }))
      .toHaveAttribute('href', 'https://www.openstreetmap.org/copyright')
    const changed = structuredClone(profile)
    changed.segments[0].points[0].latitude_deg += 0.01
    rerender(<RouteMap profile={changed} selected={0} />)
    expect(screen.getByRole('button', { name: 'OpenStreetMap laden' })).toBeInTheDocument()
    expect(container.querySelectorAll('img.leaflet-tile')).toHaveLength(0)
  })
  it('keeps the route visible when tiles fail and supports switching back offline', async () => {
    const { container } = render(<RouteMap profile={profile} selected={0} />)
    fireEvent.click(screen.getByRole('button', { name: 'OpenStreetMap laden' }))
    const tile = container.querySelector('img.leaflet-tile')
    expect(tile).not.toBeNull()
    fireEvent.error(tile!)
    expect(await screen.findByRole('alert')).toHaveTextContent('Streckenlinie und Höhenprofil bleiben verfügbar')
    expect(container.querySelectorAll('.route-map-line')).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Online-Karte ausblenden' }))
    expect(container.querySelectorAll('img.leaflet-tile')).toHaveLength(0)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
  it('does not request unsuitable Mercator tiles at the poles and cleans up for remount', () => {
    const polar = structuredClone(profile)
    polar.segments[0].points[0].latitude_deg = 90
    const first = render(<RouteMap profile={polar} selected={0} />)
    expect(screen.getByRole('button', { name: 'OpenStreetMap laden' })).toBeDisabled()
    expect(screen.getByText(/Polbereich/)).toBeInTheDocument()
    first.unmount()
    const second = render(<RouteMap profile={profile} selected={0} />)
    expect(second.container.querySelectorAll('.leaflet-container')).toHaveLength(1)
  })
})
