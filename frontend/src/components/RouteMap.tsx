import { useEffect, useMemo, useRef, useState } from 'react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { RouteProfileData } from '../api/routes'
import { mapGeometry } from '../features/mapGeometry'
import type { MapPosition } from '../api/sessions'

const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" '
  + 'rel="noopener noreferrer">OpenStreetMap</a> contributors'

export default function RouteMap({ profile, selected = -1, position, comparison, live = false }: {
  profile: RouteProfileData; selected?: number; position?: MapPosition;
  comparison?: MapPosition; live?: boolean
}) {
  const geometry = useMemo(() => ({ ...mapGeometry(profile), live }), [profile, live])
  const container = useRef<HTMLDivElement | null>(null)
  const map = useRef<L.Map | null>(null)
  const marker = useRef<L.CircleMarker | null>(null)
  const originalMarker = useRef<L.CircleMarker | null>(null)
  const tiles = useRef<L.TileLayer | null>(null)
  const [onlineFor, setOnlineFor] = useState<typeof geometry | null>(null)
  const [errorFor, setErrorFor] = useState<typeof geometry | null>(null)
  const online = onlineFor === geometry

  useEffect(() => {
    if (!container.current || geometry.points.length === 0) return
    const instance = L.map(container.current, {
      crs: geometry.polar ? L.CRS.EPSG4326 : L.CRS.EPSG3857,
      zoomControl: false, scrollWheelZoom: false, zoomAnimation: false, minZoom: 0, maxZoom: 19,
    })
    map.current = instance
    L.control.zoom({ zoomInTitle: 'Vergrößern', zoomOutTitle: 'Verkleinern' }).addTo(instance)
    if (!geometry.polar) L.control.scale({ imperial: false }).addTo(instance)
    geometry.segments.forEach(segment => {
      if (segment.coordinates.length === 0) return
      L.polyline(segment.coordinates, { color: '#205d49', weight: 4,
        className: 'route-map-line' }).addTo(instance)
      const first = segment.coordinates[0]
      const last = segment.coordinates[segment.coordinates.length - 1]
      const label = ' · Track ' + segment.track + ', Segment ' + segment.segment
      const same = first[0] === last[0] && first[1] === last[1]
      L.circleMarker(first, { radius: 5, color: '#fff', weight: 2, fillColor: '#21794e',
        fillOpacity: 1, className: 'route-map-start' }).bindTooltip(
        (same ? 'Start und Ziel' : 'Start') + label).addTo(instance)
      L.circleMarker(last, { radius: same ? 3.5 : 5, color: '#fff', weight: 2,
        fillColor: '#a33c32', fillOpacity: 1, className: 'route-map-finish' })
        .bindTooltip('Ziel' + label).addTo(instance)
    })
    marker.current = L.circleMarker(geometry.points[0], { radius: 9, color: '#bd7e12', weight: 3,
      fillColor: '#bd7e12', fillOpacity: 0.1,
      className: live ? 'route-map-live' : 'route-map-selected' })
      .bindTooltip(live ? 'Aktuelles Training' : 'Gewählter Profilpunkt').addTo(instance)
    originalMarker.current = L.circleMarker(geometry.points[0], { radius: 5, color: '#fff', weight: 2,
      fillColor: '#1565c0', fillOpacity: 0, opacity: 0, className: 'route-map-original' })
      .bindTooltip('Originalfahrt bei gleicher Trainingszeit').addTo(instance)
    instance.fitBounds(L.latLngBounds(geometry.points), { padding: [24, 24], maxZoom: 16 })
    let needsInitialFit = container.current.clientWidth === 0
    const resize = () => {
      instance.invalidateSize({ pan: false })
      if (needsInitialFit && container.current && container.current.clientWidth > 0) {
        instance.fitBounds(L.latLngBounds(geometry.points), { padding: [24, 24], maxZoom: 16 })
        needsInitialFit = false
      }
    }
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null
    observer?.observe(container.current)
    window.addEventListener('resize', resize)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', resize)
      tiles.current?.off('tileerror')
      tiles.current = null; marker.current = null; originalMarker.current = null; map.current = null
      instance.remove()
    }
  }, [geometry, live])

  useEffect(() => {
    const align = (point: MapPosition): L.LatLngTuple => [point.latitude_deg,
      point.longitude_deg + 360 * Math.round(((geometry.points[0]?.[1] ?? 0) - point.longitude_deg) / 360)]
    const point = live ? (position ? align(position) : undefined) : geometry.points[selected]
    if (point) {
      marker.current?.setLatLng(point).setStyle({ opacity: 1, fillOpacity: 0.1 })
    } else {
      marker.current?.setStyle({ opacity: 0, fillOpacity: 0 })
    }
    if (comparison) originalMarker.current?.setLatLng(align(comparison)).setStyle({ opacity: 1, fillOpacity: 1 })
    else originalMarker.current?.setStyle({ opacity: 0, fillOpacity: 0 })
  }, [geometry, selected, position, comparison, live])

  function fitRoute() {
    if (geometry.points.length) map.current?.fitBounds(L.latLngBounds(geometry.points),
      { padding: [24, 24], maxZoom: 16 })
  }

  function toggleOnline() {
    if (!map.current || geometry.polar) return
    if (online) {
      tiles.current?.off('tileerror')
      tiles.current?.remove()
      tiles.current = null
      setOnlineFor(null)
    } else {
      const layer = L.tileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: 19,
        keepBuffer: 0, updateWhenIdle: true, updateWhenZooming: false,
        referrerPolicy: 'strict-origin-when-cross-origin' })
      tiles.current = layer
      layer.on('tileerror', () => { if (tiles.current === layer) setErrorFor(geometry) })
      layer.addTo(map.current)
      setErrorFor(null)
      setOnlineFor(geometry)
    }
  }

  return <div className="route-map" role="region" aria-label={live ? 'Live-Streckenkarte' : 'Streckenkarte'}>
    <h4>Streckenkarte</h4>
    {geometry.points.length > 0 ? <div ref={container} className="route-map-canvas"
      aria-label="Geografische GPX-Strecke, mit Pfeiltasten verschiebbar" /> :
      <p>In dieser begrenzten Vorschau sind keine GPS-Punkte enthalten.</p>}
    <p className="map-legend"><span className="map-start">●</span> Start
      {' · '}<span className="map-finish">●</span> Ziel
      {' · '}<span className="map-selected">●</span> {live ? 'Training (Gold)' : 'Gewählter Profilpunkt'}
      {live && <>{' · '}<span className="map-original">●</span> Originalfahrt (Blau)</>}</p>
    <div className="actions">
      <button type="button" className="secondary" disabled={!geometry.points.length}
        onClick={fitRoute}>Gesamte Strecke</button>
      <button type="button" className="secondary" disabled={geometry.polar || !geometry.points.length}
        onClick={toggleOnline}>{online ? 'Online-Karte ausblenden' : 'OpenStreetMap laden'}</button>
    </div>
    <p className="hint">{online ? 'Straßenkarte von OpenStreetMap ist eingeschaltet.' :
      'Streckenlinie ist offline verfügbar. Für Straßen und Ortsnamen OpenStreetMap laden.'}
      {' '}Dabei werden IP-Adresse und angefragter Kartenbereich an OpenStreetMap übermittelt.
      Die GPX-Datei wird nicht übertragen.</p>
    {geometry.polar && <p className="hint">Polbereich: geografische Offline-Darstellung.
      OpenStreetMap-Kacheln sind für diese Breiten nicht geeignet.</p>}
    {online && errorFor === geometry && <p role="alert" className="error">
      Straßenkarte konnte nicht vollständig geladen werden. Streckenlinie und Höhenprofil bleiben verfügbar.
    </p>}
  </div>
}
