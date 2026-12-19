import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import RouteMap, { LIVE_POINT_OFFSET, TILE_RETRY_DELAYS_MS } from '../src/components/RouteMap'
import { profile } from './profileFixture'
import * as L from 'leaflet'
import { routeBearing } from '../src/features/mapBearing'

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
})
afterEach(() => { vi.restoreAllMocks() })
// The live point sits horizontally centred in the lower third (ADR 0028).
function expectLivePoint(map: L.Map, lat: number, lng: number) {
  const point = map.latLngToContainerPoint([lat, lng])
  const size = map.getSize()
  expect(point.x).toBeCloseTo(size.x / 2, 0)
  expect(point.y).toBeCloseTo(size.y * (0.5 + LIVE_POINT_OFFSET), 0)
  expect(point.y / size.y).toBeGreaterThan(2 / 3)
}

// Rotation in degrees from an inline `rotate(...)` style (jsdom shortens the number).
function rotation(element: Element | null) {
  const match = /^rotate\((-?[\d.]+)deg\)$/.exec((element as HTMLElement | null)?.style.transform ?? '')
  return match ? Number(match[1]) : Number.NaN
}

describe('route map', () => {
  it.each([0, -33.9, 52.52, 66, 80, 85])('starts at 500 m at latitude %s, independent of route length', latitude => {
    const data = structuredClone(profile)
    data.segments[0].points[0].latitude_deg = latitude
    data.segments[0].points[1].latitude_deg = latitude
    data.segments[0].points[0].longitude_deg = 179.99
    data.segments[0].points[1].longitude_deg = -150
    const { container } = render(<RouteMap profile={data} />)
    expect(container.querySelector('.leaflet-control-scale-line')).toHaveTextContent('500 m')
  })
  it('uses the restored training latitude initially and never resets a later chosen zoom', () => {
    const view = vi.spyOn(L.Map.prototype, 'setView')
    const { container, rerender } = render(<RouteMap profile={profile} live
      position={{ latitude_deg: 66, longitude_deg: 13.4 }} />)
    const map = view.mock.contexts.at(-1)! as L.Map
    expect(container.querySelector('.leaflet-control-scale-line')).toHaveTextContent('500 m')
    map.setZoom(map.getZoom() + 2)
    const zoom = map.getZoom()
    rerender(<RouteMap profile={profile} live position={{ latitude_deg: 67, longitude_deg: 13.5 }} />)
    fireEvent(window, new Event('resize'))
    expect(map.getZoom()).toBe(zoom)
  })
  it('preserves a manual zoom chosen before the first fresh training position', () => {
    const view = vi.spyOn(L.Map.prototype, 'setView')
    const { rerender } = render(<RouteMap profile={profile} live />)
    const map = view.mock.contexts.at(-1)! as L.Map
    map.setZoom(map.getZoom() + 1)
    const zoom = map.getZoom()
    rerender(<RouteMap profile={profile} live position={{ latitude_deg: 66, longitude_deg: 13.4 }} />)
    expect(map.getZoom()).toBe(zoom)
  })
  it.each([false, true])('keeps 500 m and the start centered when a hidden map becomes visible (live %s)', live => {
    const view = vi.spyOn(L.Map.prototype, 'setView')
    const width = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(0)
    const { container } = render(<RouteMap profile={profile} live={live}
      position={live ? { latitude_deg: 52.52, longitude_deg: 13.4 } : undefined} />)
    const map = view.mock.contexts.at(-1)! as L.Map
    width.mockReturnValue(640)
    fireEvent(window, new Event('resize'))
    expect(container.querySelector('.leaflet-control-scale-line')).toHaveTextContent('500 m')
    if (live) expectLivePoint(map, 52.52, 13.4)
    else {
      expect(map.getCenter().lat).toBeCloseTo(52.52, 4)
      expect(map.getCenter().lng).toBeCloseTo(13.4, 4)
    }
  })
  it('keeps the live training in the lower third at the chosen zoom on updates, zoom and resize without a centering button', () => {
    const view = vi.spyOn(L.Map.prototype, 'setView')
    const fit = vi.spyOn(L.Map.prototype, 'fitBounds')
    const first = { latitude_deg: 52.52, longitude_deg: 13.4 }
    const { container, rerender } = render(<RouteMap profile={profile} live position={first} />)
    const map = view.mock.contexts.at(-1)! as L.Map
    const element = container.querySelector('.leaflet-container')
    expectLivePoint(map, first.latitude_deg, first.longitude_deg)
    map.setZoom(map.getZoom() + 1)
    expectLivePoint(map, first.latitude_deg, first.longitude_deg)
    const zoom = map.getZoom()
    const next = { latitude_deg: 52.521, longitude_deg: 13.401 }
    rerender(<RouteMap profile={profile} live position={next}
      comparison={{ latitude_deg: 52.53, longitude_deg: 13.42 }} comparisonState="behind" />)
    fireEvent.focus(container.querySelector('.route-map-original')!)
    expectLivePoint(map, next.latitude_deg, next.longitude_deg)
    expect(map.getZoom()).toBe(zoom)
    fireEvent(window, new Event('resize'))
    expect(screen.queryByRole('button', { name: 'Training zentrieren' })).not.toBeInTheDocument()
    expect(map.getZoom()).toBe(zoom)
    expectLivePoint(map, next.latitude_deg, next.longitude_deg)
    expect(container.querySelector('.leaflet-container')).toBe(element)
    expect(fit).not.toHaveBeenCalled()
    expect(map.dragging.enabled()).toBe(false)
    expect(map.options.doubleClickZoom).toBe('center')
    const pan = vi.spyOn(L.Map.prototype, 'panTo')
    rerender(<RouteMap profile={profile} live />)
    fireEvent(window, new Event('resize'))
    expect(pan).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: 'Training zentrieren' })).not.toBeInTheDocument()
    expect(container.querySelector('.route-map-live')).toHaveAttribute('fill-opacity', '0')
  })
  it.each([false, true])('centers unwrapped dateline coordinates with polar projection %s', polar => {
    const data = structuredClone(profile)
    data.segments[0].points[0].latitude_deg = polar ? 89 : 52
    data.segments[0].points[0].longitude_deg = 179.99
    data.segments[0].points[1].latitude_deg = polar ? 89 : 52
    data.segments[0].points[1].longitude_deg = -179.99
    const pan = vi.spyOn(L.Map.prototype, 'setView')
    render(<RouteMap profile={data} live position={{ latitude_deg: polar ? 89 : 52, longitude_deg: -179.995 }} />)
    const map = pan.mock.contexts.at(-1)! as L.Map
    expect(map.getCenter().lng).toBeCloseTo(180.005, 2)
    expectLivePoint(map, polar ? 89 : 52, 180.005)
  })
  it('shows geometry and automatically loads OSM at a 500-m starting scale', () => {
    const { container } = render(<RouteMap profile={profile} selected={0} />)
    expect(screen.getByRole('region', { name: 'Streckenkarte' })).toBeInTheDocument()
    expect(container.querySelectorAll('.route-map-line')).toHaveLength(1)
    expect(container.querySelectorAll('.route-map-start')).toHaveLength(1)
    expect(container.querySelectorAll('.route-map-finish')).toHaveLength(1)
    expect(container.querySelectorAll('.route-map-selected')).toHaveLength(1)
    expect(container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(0)
    expect(container.querySelector('.leaflet-control-scale-line')).toHaveTextContent('500 m')
    expect(screen.getByRole('button', { name: 'Gesamte Strecke' })).toBeEnabled()
  })
  it('moves the selected marker with the profile point', async () => {
    const { container, rerender } = render(<RouteMap profile={profile} selected={0} />)
    const before = container.querySelector('.route-map-selected')?.getAttribute('d')
    rerender(<RouteMap profile={profile} selected={1} />)
    await waitFor(() => expect(container.querySelector('.route-map-selected')?.getAttribute('d'))
      .not.toBe(before))
  })
  it('loads tiles with attribution automatically, including on new geometry', () => {
    const { container, rerender } = render(<RouteMap profile={profile} selected={0} />)
    expect(container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'OpenStreetMap' }))
      .toHaveAttribute('href', 'https://www.openstreetmap.org/copyright')
    const changed = structuredClone(profile)
    changed.segments[0].points[0].latitude_deg += 0.01
    rerender(<RouteMap profile={changed} selected={0} />)
    expect(screen.queryByRole('button', { name: 'OpenStreetMap laden' })).not.toBeInTheDocument()
    expect(container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(0)
    expect(container.querySelector('.leaflet-control-scale-line')).toHaveTextContent('500 m')
  })
  it('retries a failed tile and reports only a tile that keeps failing; the report clears once it loads (#164)', () => {
    vi.useFakeTimers()
    try {
      const { container } = render(<RouteMap profile={profile} selected={0} />)
      const tile = container.querySelector('img.leaflet-tile') as HTMLImageElement
      expect(tile).not.toBeNull()
      const url = tile.src
      for (const delay of TILE_RETRY_DELAYS_MS) {
        fireEvent.error(tile)
        expect(screen.queryByRole('alert')).not.toBeInTheDocument()
        tile.removeAttribute('src')
        act(() => { vi.advanceTimersByTime(delay) })
        expect(tile.src).toBe(url) // the same tile is requested again
      }
      fireEvent.error(tile)
      expect(screen.getByRole('alert')).toHaveTextContent('Streckenlinie und Höhenprofil bleiben verfügbar')
      expect(container.querySelectorAll('.route-map-line')).toHaveLength(1)
      fireEvent.load(tile)
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    } finally { vi.useRealTimers() }
  })
  it('never reports a tile that loads on a retry', () => {
    vi.useFakeTimers()
    try {
      const { container } = render(<RouteMap profile={profile} selected={0} />)
      const tile = container.querySelector('img.leaflet-tile') as HTMLImageElement
      fireEvent.error(tile)
      act(() => { vi.advanceTimersByTime(TILE_RETRY_DELAYS_MS[0]) })
      fireEvent.load(tile)
      act(() => { vi.advanceTimersByTime(60_000) })
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    } finally { vi.useRealTimers() }
  })
  it('turns only the map pane around the live point into the direction of travel; controls stay upright (#167)', () => {
    const { container, rerender } = render(<RouteMap profile={profile} live
      position={{ latitude_deg: 52.52, longitude_deg: 13.4 }} distance_m={0} />)
    const rotor = container.querySelector('.route-map-rotor') as HTMLElement
    expect(rotor).not.toBeNull()
    expect(rotor.querySelector('.leaflet-map-pane')).not.toBeNull()
    expect(rotor.querySelector('.leaflet-control-zoom')).toBeNull()
    expect(rotor.querySelector('.leaflet-control-scale')).toBeNull()
    expect(rotor.style.transformOrigin).toBe(`50% ${(0.5 + LIVE_POINT_OFFSET) * 100}%`)
    // The fixture heads north-east: the map turns left by that bearing, at once on the first frame.
    const bearing = routeBearing(profile, 0)!
    expect(bearing).toBeGreaterThan(20)
    expect(bearing).toBeLessThan(45)
    expect(rotation(rotor)).toBeCloseTo(-bearing, 3)
    expect(rotor.style.transition).toBe('none')
    expect(rotation(container.querySelector('.route-map-north-arrow'))).toBeCloseTo(-bearing, 3)
    // Without a fresh position the last direction stays.
    rerender(<RouteMap profile={profile} live distance_m={0} />)
    expect(rotation(rotor)).toBeCloseTo(-bearing, 3)
  })
  it('switches between heading-up and north-up with the north arrow (#167)', () => {
    const { container } = render(<RouteMap profile={profile} live
      position={{ latitude_deg: 52.52, longitude_deg: 13.4 }} distance_m={0} />)
    const rotor = container.querySelector('.route-map-rotor') as HTMLElement
    const toggle = screen.getByRole('button', { name: /Fahrtrichtung oben\. Auf Norden oben umschalten/ })
    expect(toggle).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(toggle)
    expect(rotation(rotor)).toBe(0)
    expect(rotor.style.transition).toBe('')
    const back = screen.getByRole('button', { name: /Norden oben\. Auf Fahrtrichtung oben umschalten/ })
    expect(back).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(back)
    expect(rotation(rotor)).toBeCloseTo(-routeBearing(profile, 0)!, 3)
  })
  it('loads tiles for the whole turned view, but keeps the preview and polar maps north-up (#167)', () => {
    const preview = render(<RouteMap profile={profile} selected={0} />)
    const previewTiles = preview.container.querySelectorAll('img.leaflet-tile').length
    expect(preview.container.querySelector('.route-map-rotor')).toBeNull()
    expect(screen.queryByRole('button', { name: /Norden oben/ })).not.toBeInTheDocument()
    preview.unmount()
    const live = render(<RouteMap profile={profile} live position={{ latitude_deg: 52.52, longitude_deg: 13.4 }} distance_m={0} />)
    expect(live.container.querySelectorAll('img.leaflet-tile').length).toBeGreaterThan(previewTiles)
    live.unmount()
    const polar = structuredClone(profile)
    polar.segments[0].points[0].latitude_deg = 89
    polar.segments[0].points[1].latitude_deg = 89.001
    const polarMap = render(<RouteMap profile={polar} live position={{ latitude_deg: 89, longitude_deg: 13.4 }} distance_m={0} />)
    expect(polarMap.container.querySelector('.route-map-rotor')).toBeNull()
    expect(screen.queryByRole('button', { name: /Norden oben/ })).not.toBeInTheDocument()
  })
  it('removes the turning layer when the map is rebuilt', () => {
    const { container, rerender } = render(<RouteMap profile={profile} live distance_m={0} />)
    const changed = structuredClone(profile)
    changed.segments[0].points[1].latitude_deg += 0.001
    rerender(<RouteMap profile={changed} live distance_m={0} />)
    expect(container.querySelectorAll('.route-map-rotor')).toHaveLength(1)
    expect(container.querySelectorAll('.leaflet-map-pane')).toHaveLength(1)
  })
  it('does not request unsuitable Mercator tiles at the poles and cleans up for remount', () => {
    const polar = structuredClone(profile)
    polar.segments[0].points[0].latitude_deg = 90
    const first = render(<RouteMap profile={polar} selected={0} />)
    expect(first.container.querySelectorAll('img.leaflet-tile')).toHaveLength(0)
    expect(screen.getByText(/Polbereich/)).toBeInTheDocument()
    first.unmount()
    const second = render(<RouteMap profile={profile} selected={0} />)
    expect(second.container.querySelectorAll('.leaflet-container')).toHaveLength(1)
  })
})
