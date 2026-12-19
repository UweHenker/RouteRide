import { useEffect, useMemo, useRef, useState } from 'react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { RouteProfileData } from '../api/routes'
import { mapGeometry } from '../features/mapGeometry'
import type { MapPosition } from '../api/sessions'
import { comparisonAppearance, type ComparisonState } from '../features/comparisonAppearance'

const START_SCALE_M = 500
const SCALE_WIDTH_PX = 100
const MAX_ZOOM = 19

function startZoom(map: L.Map, point: L.LatLngTuple) {
  // Choose the closest integer zoom whose 100-px scale rounds to 500 m.
  // Measuring with the map CRS also handles latitude and the antimeridian.
  for (let zoom = MAX_ZOOM; zoom >= 0; zoom--) {
    const pixel = map.project(point, zoom).add([SCALE_WIDTH_PX, 0])
    if (map.distance(point, map.unproject(pixel, zoom)) >= START_SCALE_M) return zoom
  }
  return 0
}

const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
// #164: Leaflet never requests a failed tile again, so one transient failure at the leading edge of the
// ride left a blank area for the rest of the ride. Retry each tile a few times with growing pauses
// (few extra requests, within the OSM tile usage policy); only a tile that still fails is reported.
export const TILE_RETRY_DELAYS_MS = [2_000, 5_000, 15_000] as const
// Tiles kept around the visible area: moving along the route reuses them instead of loading again.
const TILE_KEEP_BUFFER = 2
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" '
  + 'rel="noopener noreferrer">OpenStreetMap</a> contributors'

// The live training point sits in the lower third (70 % of the height), so more of the road ahead
// is visible (ADR 0028). 0.2 = 70 % - 50 %.
export const LIVE_POINT_OFFSET = 0.2
function liveCenter(map: L.Map, point: L.LatLngExpression, zoom = map.getZoom()): L.LatLng {
  const shifted = map.project(point, zoom).subtract([0, map.getSize().y * LIVE_POINT_OFFSET])
  return map.unproject(shifted, zoom)
}

export default function RouteMap({ profile, selected = -1, position, comparison, live = false, comparisonState = 'unavailable' }: {
  profile: RouteProfileData; selected?: number; position?: MapPosition;
  comparison?: MapPosition; live?: boolean; comparisonState?: ComparisonState
}) {
  const geometry = useMemo(() => ({ ...mapGeometry(profile), live }), [profile, live])
  const container = useRef<HTMLDivElement | null>(null)
  const map = useRef<L.Map | null>(null)
  const marker = useRef<L.CircleMarker | null>(null)
  const followPoint = useRef<L.LatLngTuple | null>(null)
  const originalMarker = useRef<L.Marker | null>(null)
  const tiles = useRef<L.TileLayer | null>(null)
  const initialTrainingScale = useRef(false)
  const [errorFor, setErrorFor] = useState<typeof geometry | null>(null)
  const online = !geometry.polar && geometry.points.length > 0

  useEffect(() => {
    if (!container.current || geometry.points.length === 0) return
    const instance = L.map(container.current, {
      crs: geometry.polar ? L.CRS.EPSG4326 : L.CRS.EPSG3857,
      zoomControl: false, scrollWheelZoom: false, zoomAnimation: false, minZoom: 0, maxZoom: MAX_ZOOM,
      dragging: !live, boxZoom: !live, keyboardPanDelta: live ? 0 : 80,
      doubleClickZoom: live ? 'center' : true, touchZoom: live ? 'center' : true,
    })
    map.current = instance
    L.control.zoom({ zoomInTitle: 'Vergrößern', zoomOutTitle: 'Verkleinern' }).addTo(instance)
    if (!geometry.polar) L.control.scale({ imperial: false, maxWidth: SCALE_WIDTH_PX }).addTo(instance)
    geometry.segments.forEach(segment => {
      if (segment.coordinates.length === 0) return
      L.polyline(segment.coordinates, { color: '#333', weight: 4,
        className: 'route-map-line' }).addTo(instance)
      const first = segment.coordinates[0]
      const last = segment.coordinates[segment.coordinates.length - 1]
      const label = ' · Track ' + segment.track + ', Segment ' + segment.segment
      const same = first[0] === last[0] && first[1] === last[1]
      L.circleMarker(first, { radius: 5, color: '#fff', weight: 2, fillColor: '#555',
        fillOpacity: 1, className: 'route-map-start' }).bindTooltip(
        (same ? 'Start und Ziel' : 'Start') + label).addTo(instance)
      L.circleMarker(last, { radius: same ? 3.5 : 5, color: '#fff', weight: 2,
        fillColor: '#aaa', fillOpacity: 1, className: 'route-map-finish' })
        .bindTooltip('Ziel' + label).addTo(instance)
    })
    marker.current = L.circleMarker(geometry.points[0], { radius: 9, color: '#111', weight: 3,
      fillColor: '#111', fillOpacity: 1,
      className: live ? 'route-map-live' : 'route-map-selected' })
      .bindTooltip(live ? 'Aktuelles Training' : 'Gewählter Profilpunkt').addTo(instance)
    originalMarker.current = L.marker(geometry.points[0], { opacity: 0, autoPanOnFocus: !live,
      icon: L.divIcon({ className: 'route-map-original', html: '<span class="original-map-diamond"></span>',
        iconSize: [14, 14], iconAnchor: [7, 7] }) })
      .bindTooltip('Originalfahrt bei gleicher Trainingszeit').addTo(instance)
    if (geometry.polar) {
      instance.fitBounds(L.latLngBounds(geometry.points), { padding: [24, 24], maxZoom: 16 })
    } else {
      instance.setView(geometry.points[0], startZoom(instance, geometry.points[0]))
    }
    initialTrainingScale.current = live && !geometry.polar
    instance.on('zoomend', () => {
      initialTrainingScale.current = false
      // Zooming happens around the map centre; put the live point back into the lower third.
      if (live && followPoint.current) instance.panTo(liveCenter(instance, followPoint.current), { animate: false })
    })
    let needsInitialFit = geometry.polar && container.current.clientWidth === 0
    let needsInitialCenter = !geometry.polar && (container.current.clientWidth === 0 || container.current.clientHeight === 0)
    const resize = () => {
      instance.invalidateSize({ pan: false })
      if (needsInitialFit && container.current && container.current.clientWidth > 0) {
        instance.fitBounds(L.latLngBounds(geometry.points), { padding: [24, 24], maxZoom: 16 })
        needsInitialFit = false
      }
      if (needsInitialCenter && container.current && container.current.clientWidth > 0 && container.current.clientHeight > 0) {
        instance.panTo(live && followPoint.current ? liveCenter(instance, followPoint.current) : geometry.points[0], { animate: false })
        needsInitialCenter = false
      }
      if (live && followPoint.current) instance.panTo(liveCenter(instance, followPoint.current), { animate: false })
    }
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null
    observer?.observe(container.current)
    window.addEventListener('resize', resize)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', resize)
      tiles.current?.off('tileerror')
      tiles.current = null; marker.current = null; originalMarker.current = null; map.current = null; followPoint.current = null
      instance.remove()
    }
  }, [geometry, live])

  useEffect(() => {
    const appearance = comparisonAppearance[comparisonState]
    marker.current?.setStyle({ color: live ? '#fff' : '#111',
      fillColor: live ? appearance.color : '#111' })
    marker.current?.setTooltipContent(live ? `Training: ${appearance.label}` : 'Gewählter Profilpunkt')
    marker.current?.getElement()?.setAttribute('aria-label', live ? `Training: ${appearance.label}` : 'Gewählter Profilpunkt')
    const align = (point: MapPosition): L.LatLngTuple => [point.latitude_deg,
      point.longitude_deg + 360 * Math.round(((geometry.points[0]?.[1] ?? 0) - point.longitude_deg) / 360)]
    const point = live ? (position ? align(position) : undefined) : geometry.points[selected]
    followPoint.current = live && point ? point : null
    if (point) {
      marker.current?.setLatLng(point).setStyle({ opacity: 1, fillOpacity: 1 })
      if (live && map.current) {
        if (initialTrainingScale.current) {
          initialTrainingScale.current = false
          const zoom = startZoom(map.current, point)
          map.current.setView(liveCenter(map.current, point, zoom), zoom, { animate: false })
        } else {
          map.current.panTo(liveCenter(map.current, point), { animate: false })
        }
      }
    } else {
      marker.current?.setStyle({ opacity: 0, fillOpacity: 0 })
    }
    if (comparison) originalMarker.current?.setLatLng(align(comparison)).setOpacity(1)
    else originalMarker.current?.setOpacity(0)
  }, [geometry, selected, position, comparison, live, comparisonState])

  function fitRoute() {
    if (geometry.points.length) map.current?.fitBounds(L.latLngBounds(geometry.points),
      { padding: [24, 24], maxZoom: 16 })
  }

  useEffect(() => {
    const instance = map.current
    if (!instance || geometry.polar || !geometry.points.length) return
    const layer = L.tileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: MAX_ZOOM,
      keepBuffer: TILE_KEEP_BUFFER, updateWhenIdle: true, updateWhenZooming: false,
      referrerPolicy: 'strict-origin-when-cross-origin' })
    tiles.current = layer
    const attempts = new Map<string, number>()
    const failed = new Set<string>()
    const timers = new Set<number>()
    const key = (coords: L.Coords) => `${coords.z}/${coords.x}/${coords.y}`
    const report = () => { if (tiles.current === layer) setErrorFor(failed.size ? geometry : null) }
    layer.on('tileerror', (event: L.TileErrorEvent) => {
      const id = key(event.coords)
      const attempt = attempts.get(id) ?? 0
      const delay = TILE_RETRY_DELAYS_MS[attempt]
      if (delay === undefined) { failed.add(id); report(); return }
      attempts.set(id, attempt + 1)
      const tile = event.tile
      const timer = window.setTimeout(() => {
        timers.delete(timer)
        // Request the same URL again; Leaflet's own load/error handlers stay attached to the image.
        if (tiles.current === layer && tile.isConnected) tile.src = layer.getTileUrl(event.coords)
      }, delay)
      timers.add(timer)
    })
    layer.on('tileload', (event: L.TileEvent) => {
      const id = key(event.coords)
      attempts.delete(id)
      if (failed.delete(id)) report()
    })
    layer.on('tileunload', (event: L.TileEvent) => {
      const id = key(event.coords)
      attempts.delete(id)
      if (failed.delete(id)) report()
    })
    layer.addTo(instance)
    return () => {
      timers.forEach(timer => window.clearTimeout(timer))
      layer.off('tileerror tileload tileunload')
      layer.remove()
      if (tiles.current === layer) tiles.current = null
    }
  }, [geometry])

  return <div className="route-map" role="region" aria-label={live ? 'Live-Streckenkarte' : 'Streckenkarte'}>
    <h4>Streckenkarte</h4>
    {geometry.points.length > 0 ? <div ref={container} className="route-map-canvas"
      aria-label={live ? 'Geografische Strecke, folgt dem Trainingspunkt' : 'Geografische Strecke, mit Pfeiltasten verschiebbar'} /> :
      <p>In dieser begrenzten Vorschau sind keine GPS-Punkte enthalten.</p>}
    <p className="map-legend"><span className="map-start">●</span> Start
      {' · '}<span className="map-finish">●</span> Ziel
      {' · '}<span className="map-selected" style={live ? { color: comparisonAppearance[comparisonState].color } : undefined}>●</span>
      {' '}{live ? `Training: ${comparisonAppearance[comparisonState].label}` : 'Gewählter Profilpunkt'}
      {live && <>{' · '}<span className="map-original">◆</span> Originalfahrt (gelb)</>}</p>
    {!live && <div className="actions">
      <button type="button" className="secondary" disabled={!geometry.points.length}
        onClick={fitRoute}>Gesamte Strecke</button>
    </div>}
    <p className="hint">{online ? 'OpenStreetMap wird automatisch geladen.' :
      'Streckenlinie ist offline verfügbar.'}
      {online && <> Dabei werden IP-Adresse und angefragter Kartenbereich an OpenStreetMap übermittelt.
        Die Streckendatei wird nicht übertragen.</>}</p>
    {geometry.polar && <p className="hint">Polbereich: geografische Offline-Darstellung.
      OpenStreetMap-Kacheln sind für diese Breiten nicht geeignet.</p>}
    {online && errorFor === geometry && <p role="alert" className="error">
      Straßenkarte konnte nicht vollständig geladen werden. Streckenlinie und Höhenprofil bleiben verfügbar.
    </p>}
  </div>
}
