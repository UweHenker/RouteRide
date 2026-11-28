import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import RouteMap from '../src/components/RouteMap'
import { profile } from './profileFixture'
import * as L from 'leaflet'

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
})
afterEach(() => { vi.restoreAllMocks() })

describe('route map', () => {
  it('keeps the live training centered at the chosen zoom on updates, resize and explicit centering', () => {
    const pan = vi.spyOn(L.Map.prototype, 'panTo')
    const fit = vi.spyOn(L.Map.prototype, 'fitBounds')
    const first = { latitude_deg: 52.52, longitude_deg: 13.4 }
    const { container, rerender } = render(<RouteMap profile={profile} live position={first} />)
    const map = pan.mock.contexts.at(-1)! as L.Map
    const element = container.querySelector('.leaflet-container')
    expect(map.getCenter().lat).toBeCloseTo(first.latitude_deg, 4)
    expect(map.getCenter().lng).toBeCloseTo(first.longitude_deg, 4)
    map.setZoom(map.getZoom() + 1)
    const zoom = map.getZoom()
    const next = { latitude_deg: 52.521, longitude_deg: 13.401 }
    rerender(<RouteMap profile={profile} live position={next}
      comparison={{ latitude_deg: 52.53, longitude_deg: 13.42 }} comparisonState="behind" />)
    fireEvent.focus(container.querySelector('.route-map-original')!)
    expect(map.getCenter().lat).toBeCloseTo(next.latitude_deg, 4)
    expect(map.getCenter().lng).toBeCloseTo(next.longitude_deg, 4)
    expect(map.getZoom()).toBe(zoom)
    fireEvent(window, new Event('resize'))
    fireEvent.click(screen.getByRole('button', { name: 'Training zentrieren' }))
    expect(map.getZoom()).toBe(zoom)
    expect(map.getCenter().lat).toBeCloseTo(next.latitude_deg, 4)
    expect(container.querySelector('.leaflet-container')).toBe(element)
    expect(fit).toHaveBeenCalledTimes(1)
    expect(map.dragging.enabled()).toBe(false)
    expect(map.options.doubleClickZoom).toBe('center')
    pan.mockClear()
    rerender(<RouteMap profile={profile} live />)
    fireEvent(window, new Event('resize'))
    expect(pan).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Training zentrieren' })).toBeDisabled()
    expect(container.querySelector('.route-map-live')).toHaveAttribute('fill-opacity', '0')
  })
  it.each([false, true])('centers unwrapped dateline coordinates with polar projection %s', polar => {
    const data = structuredClone(profile)
    data.segments[0].points[0].latitude_deg = polar ? 89 : 52
    data.segments[0].points[0].longitude_deg = 179.99
    data.segments[0].points[1].latitude_deg = polar ? 89 : 52
    data.segments[0].points[1].longitude_deg = -179.99
    const pan = vi.spyOn(L.Map.prototype, 'panTo')
    render(<RouteMap profile={data} live position={{ latitude_deg: polar ? 89 : 52, longitude_deg: -179.995 }} />)
    const map = pan.mock.contexts.at(-1)! as L.Map
    expect(map.getCenter().lng).toBeCloseTo(180.005, 3)
    expect(map.getCenter().lat).toBeCloseTo(polar ? 89 : 52, 3)
  })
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
