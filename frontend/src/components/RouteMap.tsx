import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { RouteProfileData } from '../api/routes'
import { mapGeometry } from '../features/mapGeometry'
import type { MapPosition } from '../api/sessions'
import { comparisonAppearance, type ComparisonState } from '../features/comparisonAppearance'
import { routeBearing, turnToward } from '../features/mapBearing'
import { nextCurveZoom, targetZoom, type CurveZoomState } from '../features/curveZoom'
import { riddenCoordinates } from '../features/profileWindow'
import PlaceSign from './PlaceSign'
import SignpostSign from './SignpostSign'
import type { SignpostEntry } from '../features/signposts'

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

// Heading-up live map (#167, ADR 0039). Only the map pane turns, around the live point; zoom buttons,
// scale and attribution stay upright. A turned view needs tiles and route lines in the whole circle
// around the live point that reaches the farthest map corner, not only in the upright rectangle.
const ROTATION_PIVOT_Y = 0.5 + LIVE_POINT_OFFSET
// Route line and markers are drawn this far (in map sizes) beyond the visible area.
const ROTATING_RENDERER_PADDING = 1
interface TiledLayerInternals { _map: L.Map; _tileZoom: number }
const tiledPixelBounds = (L.TileLayer.prototype as unknown as {
  _getTiledPixelBounds(this: L.TileLayer, center: L.LatLng): L.Bounds })._getTiledPixelBounds
// Leaflet 1.9.4 (pinned) decides in _getTiledPixelBounds which tiles to load.
const RotatableTileLayer = L.TileLayer.extend({
  _getTiledPixelBounds(this: L.TileLayer & TiledLayerInternals & { options: { coverRotation?: boolean } },
    center: L.LatLng): L.Bounds {
    if (!this.options.coverRotation) return tiledPixelBounds.call(this, center)
    const map = this._map
    const scale = map.getZoomScale(map.getZoom(), this._tileZoom)
    const size = map.getSize()
    const pivot = map.project(center, this._tileZoom).floor().add([0, size.y * LIVE_POINT_OFFSET / scale])
    const radius = Math.ceil(Math.hypot(size.x / 2, size.y * ROTATION_PIVOT_Y) / scale)
    return L.bounds(pivot.subtract([radius, radius]), pivot.add([radius, radius]))
  },
}) as unknown as new (url: string, options: L.TileLayerOptions & { coverRotation?: boolean }) => L.TileLayer

// #259: one curve zoom step takes this long. The map keeps its tiles meanwhile and scales them.
const CURVE_ZOOM_MS = 900
interface MovingMap { _moveStart(zoomChanged: boolean, noMoveStart: boolean): void
  _move(center: L.LatLng, zoom: number, data?: { flyTo: boolean }): void; _moveEnd(zoomChanged: boolean): void }
const reducedMotion = () => typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

export type RidePhase = 'riding' | 'paused' | 'over'

export default function RouteMap({ profile, selected = -1, position, distance_m, comparison, live = false, comparisonState = 'unavailable', sign, signpost, curveZoom = false, phase = 'over', speed_mps = 0 }: {
  profile: RouteProfileData; selected?: number; position?: MapPosition;
  /** Place-name sign of the place just entered, left of the live point (#194). */
  sign?: { name: string; country: string | null; key: number } | null;
  /** Road signpost of the junction ahead, above the place-name sign (ADR 0055). */
  signpost?: { entry: SignpostEntry; country: string | null; key: number } | null;
  /** Route distance of the live position; turns the live map into the direction of travel (#167). */
  distance_m?: number;
  /** #259: zoom in at tight curves of the live map; `speed_mps` is the speed on the map (time lapse included). */
  curveZoom?: boolean; phase?: RidePhase; speed_mps?: number;
  comparison?: MapPosition; live?: boolean; comparisonState?: ComparisonState
}) {
  const geometry = useMemo(() => ({ ...mapGeometry(profile), live }), [profile, live])
  const container = useRef<HTMLDivElement | null>(null)
  const map = useRef<L.Map | null>(null)
  const marker = useRef<L.CircleMarker | null>(null)
  const ridden = useRef<L.Polyline | null>(null)
  const followPoint = useRef<L.LatLngTuple | null>(null)
  const originalMarker = useRef<L.Marker | null>(null)
  const tiles = useRef<L.TileLayer | null>(null)
  const initialTrainingScale = useRef(false)
  const [errorFor, setErrorFor] = useState<typeof geometry | null>(null)
  const online = !geometry.polar && geometry.points.length > 0
  const rotatable = live && online
  const [headingUp, setHeadingUp] = useState(true)
  const rotor = useRef<HTMLDivElement | null>(null)
  const north = useRef<HTMLSpanElement | null>(null)
  // Unwrapped map rotation in degrees (null: not shown yet) and the time it was last turned.
  const angle = useRef<number | null>(null)
  const turnedAt = useRef(0)
  const turnedHeadingUp = useRef(headingUp)
  const curve = useRef<CurveZoomState | null>(null)
  // The running curve zoom: its goal and the animation frame.
  const flight = useRef<{ zoom: number; frame: number } | null>(null)
  const ownMove = useRef(false)

  /** Zoom around the live point, which stays in its place; new positions are followed meanwhile. */
  const flyToZoom = useCallback((zoom: number) => {
    const instance = map.current
    if (!instance || flight.current?.zoom === zoom || (!flight.current && instance.getZoom() === zoom)) return
    // Leaflet 1.9.4 (pinned): the same internal calls as its flyTo, but with a moving target.
    const mover = instance as unknown as MovingMap
    const own = (move: () => void) => { ownMove.current = true; try { move() } finally { ownMove.current = false } }
    const from = instance.getZoom()
    const centre = (at: number) => followPoint.current ? liveCenter(instance, followPoint.current, at) : instance.getCenter()
    if (flight.current) cancelAnimationFrame(flight.current.frame)
    else own(() => mover._moveStart(true, false))
    const finish = () => {
      flight.current = null
      own(() => { mover._move(centre(zoom), zoom); mover._moveEnd(true) })
    }
    const goal = { zoom, frame: 0 }
    flight.current = goal
    if (reducedMotion()) { finish(); return }
    const started = performance.now()
    const step = () => {
      const t = Math.min(1, (performance.now() - started) / CURVE_ZOOM_MS)
      if (t >= 1) { finish(); return }
      const at = from + (zoom - from) * t * t * (3 - 2 * t)
      own(() => mover._move(centre(at), at, { flyTo: true }))
      goal.frame = requestAnimationFrame(step)
    }
    goal.frame = requestAnimationFrame(step)
  }, [])

  useEffect(() => {
    if (!container.current || geometry.points.length === 0) return
    const instance = L.map(container.current, {
      crs: geometry.polar ? L.CRS.EPSG4326 : L.CRS.EPSG3857,
      zoomControl: false, scrollWheelZoom: false, zoomAnimation: false, minZoom: 0, maxZoom: MAX_ZOOM,
      dragging: !live, boxZoom: !live, keyboardPanDelta: live ? 0 : 80,
      doubleClickZoom: live ? 'center' : true, touchZoom: live ? 'center' : true,
      ...(live && !geometry.polar ? { renderer: L.svg({ padding: ROTATING_RENDERER_PADDING }) } : {}),
    })
    map.current = instance
    if (live && !geometry.polar) {
      // Wrap the map pane so it can turn around the live point while the controls stay upright.
      const wrapper = L.DomUtil.create('div', 'route-map-rotor')
      wrapper.style.transformOrigin = `50% ${ROTATION_PIVOT_Y * 100}%`
      container.current.insertBefore(wrapper, container.current.firstChild)
      wrapper.appendChild(instance.getPane('mapPane')!)
      rotor.current = wrapper
      angle.current = null
    }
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
    // #205: the ridden part in the training colour above the remaining route (live map only).
    ridden.current = live ? L.polyline([], { color: '#16a34a', weight: 6, interactive: false,
      className: 'route-map-ridden' }).addTo(instance) : null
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
    instance.on('zoomstart', () => {
      if (ownMove.current) return
      // Buttons, double click and pinch win: this curve keeps the zoom the rider chose (#259).
      if (flight.current) { cancelAnimationFrame(flight.current.frame); flight.current = null }
      if (curve.current) curve.current = { ...curve.current, suspended: true }
    })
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
      if (live && followPoint.current && !flight.current) instance.panTo(liveCenter(instance, followPoint.current), { animate: false })
    }
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null
    observer?.observe(container.current)
    window.addEventListener('resize', resize)
    return () => {
      observer?.disconnect()
      if (flight.current) cancelAnimationFrame(flight.current.frame)
      flight.current = null; curve.current = null
      window.removeEventListener('resize', resize)
      tiles.current?.off('tileerror')
      tiles.current = null; marker.current = null; ridden.current = null; originalMarker.current = null; map.current = null; followPoint.current = null
      instance.remove()
      rotor.current?.remove()
      rotor.current = null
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
        } else if (!flight.current) {
          map.current.panTo(liveCenter(map.current, point), { animate: false })
        }
      }
    } else {
      marker.current?.setStyle({ opacity: 0, fillOpacity: 0 })
    }
    if (comparison) originalMarker.current?.setLatLng(align(comparison)).setOpacity(1)
    else originalMarker.current?.setOpacity(0)
  }, [geometry, selected, position, comparison, live, comparisonState])

  // #259: after the effect above, so the map already follows the new position.
  useEffect(() => {
    const instance = map.current
    if (!instance || !rotatable) return
    if (!curveZoom || phase === 'over') {
      const before = curve.current
      curve.current = null
      if (before && !before.suspended) flyToZoom(before.base)
      return
    }
    // A pause or missing data changes nothing; the ride continues with the same state.
    if (phase === 'paused' || distance_m === undefined || !position) return
    const before = curve.current
    // While a zoom is running its goal counts, not the level in between.
    const zoom = flight.current?.zoom ?? instance.getZoom()
    const next = nextCurveZoom(before, profile.tight_curves ?? [], distance_m, speed_mps, before && !before.suspended ? before.base : zoom)
    curve.current = next
    if (next) { if (!next.suspended) flyToZoom(targetZoom(next, MAX_ZOOM)) }
    else if (before && !before.suspended) flyToZoom(before.base)
  }, [profile, position, distance_m, speed_mps, curveZoom, phase, rotatable, geometry, flyToZoom])

  useEffect(() => {
    ridden.current?.setLatLngs(live && distance_m !== undefined
      ? riddenCoordinates(profile, geometry.segments, distance_m) : [])
  }, [profile, geometry, distance_m, live])

  useEffect(() => {
    const wrapper = rotor.current
    if (!wrapper) return
    const target = !headingUp ? 0 : position && distance_m !== undefined ? routeBearing(profile, distance_m) : null
    if (target === null) return // keep the last direction (no position, pause, no direction)
    const now = performance.now()
    const first = angle.current === null
    const switched = turnedHeadingUp.current !== headingUp
    turnedHeadingUp.current = headingUp
    // The first direction is shown at once and a switch between heading-up and north-up turns in one
    // smooth step; while riding the map turns at most MAX_TURN_DEG_PER_S.
    const next = first ? target : turnToward(angle.current!, target,
      switched ? Number.POSITIVE_INFINITY : (now - turnedAt.current) / 1000)
    angle.current = next
    turnedAt.current = now
    wrapper.style.transition = first ? 'none' : ''
    wrapper.style.transform = `rotate(${-next}deg)`
    if (north.current) north.current.style.transform = `rotate(${-next}deg)`
  }, [profile, position, distance_m, headingUp, geometry])

  function fitRoute() {
    if (geometry.points.length) map.current?.fitBounds(L.latLngBounds(geometry.points),
      { padding: [24, 24], maxZoom: 16 })
  }

  useEffect(() => {
    const instance = map.current
    if (!instance || geometry.polar || !geometry.points.length) return
    const layer = new RotatableTileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: MAX_ZOOM, coverRotation: geometry.live,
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
    <h4 className="card-title">Streckenkarte{live && <span className="card-subtitle">Trainingsposition im Zentrum</span>}</h4>
    {geometry.points.length > 0 ? <div className="route-map-frame">
      <div ref={container} className="route-map-canvas"
        aria-label={live ? 'Geografische Strecke, folgt dem Trainingspunkt' : 'Geografische Strecke, mit Pfeiltasten verschiebbar'} />
      {rotatable && <button type="button" className="route-map-north" aria-pressed={headingUp}
        title={headingUp ? 'Fahrtrichtung oben – klicken für Norden oben' : 'Norden oben – klicken für Fahrtrichtung oben'}
        aria-label={headingUp ? 'Karte zeigt Fahrtrichtung oben. Auf Norden oben umschalten' : 'Karte zeigt Norden oben. Auf Fahrtrichtung oben umschalten'}
        onClick={() => setHeadingUp(value => !value)}>
        <span ref={north} className="route-map-north-arrow" aria-hidden="true">
          <svg viewBox="0 0 24 24" focusable="false"><path d="M12 2 18 20 12 16 6 20Z" /></svg>
          <span>N</span></span></button>}
      {live && (sign || signpost) && <div className="route-signs">
        {signpost && <SignpostSign key={`signpost-${signpost.key}`} entry={signpost.entry} country={signpost.country} />}
        {sign && <PlaceSign key={sign.key} name={sign.name} country={sign.country} />}
      </div>}
    </div> :
      <p>In dieser begrenzten Vorschau sind keine GPS-Punkte enthalten.</p>}
    <p className="map-legend"><span className="map-start">●</span> Start
      {' · '}<span className="map-finish">●</span> Ziel
      {' · '}<span className="map-selected" style={live ? { color: comparisonAppearance[comparisonState].color } : undefined}>●</span>
      {' '}{live ? `Training: ${comparisonAppearance[comparisonState].label}` : 'Gewählter Profilpunkt'}
      {live && <>{' · '}<span className="map-original">◆</span> Originalfahrt (gelb)
        {' · '}<span className="map-ridden" aria-hidden="true">━</span> Gefahren
        {' · '}<span className="map-rest" aria-hidden="true">━</span> Reststrecke</>}</p>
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
