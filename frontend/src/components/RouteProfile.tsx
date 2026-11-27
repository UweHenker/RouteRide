import { useId, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import RouteMap from './RouteMap'
import ElevationProfile from './ElevationProfile'

const km = (metres: number) => (metres / 1000).toLocaleString('de-DE', {
  minimumFractionDigits: 2, maximumFractionDigits: 2,
})
const number = (value: number | null, unit: string) => value === null ? 'Unbekannt'
  : `${value.toLocaleString('de-DE', { maximumFractionDigits: 1 })} ${unit}`

export default function RouteProfile({ profile }: { profile: RouteProfileData }) {
  const id = useId()
  const [selected, setSelected] = useState(0)
  const samples = profile.segments.flatMap(segment => segment.points.map(point => ({
    ...point, total_m: segment.offset_m + point.distance_m,
    track: segment.track_index + 1, segment: segment.segment_index + 1,
  })))
  const current = samples[selected]
  const heights = samples.flatMap(p => p.elevation_m === null ? [] : [p.elevation_m])

  return <div className="route-profile">
    <h3>Streckenprofil</h3>
    <dl>
      <div><dt>Distanz</dt><dd>{km(profile.distance_m)} km</dd></div>
      <div><dt>Höhengewinn{profile.ascent_complete ? '' : ' (Teilwert)'}</dt>
        <dd>{number(profile.ascent_m, 'm')}</dd></div>
    </dl>
    {!profile.ascent_complete && <p className="hint">Höhenangaben sind unvollständig.
      Der Höhengewinn berücksichtigt nur zusammenhängende bekannte Höhen.</p>}
    <div className="route-visuals">
    <RouteMap profile={profile} selected={selected} />
    <div className="elevation-view">
    <h4>Höhenprofil</h4>
    <ElevationProfile profile={profile} position={current ? {
      distance_m: current.total_m, elevation_m: current.elevation_m } : undefined} />
    {heights.length === 0 && <p>Für diese Vorschau sind keine Höhen verfügbar.</p>}
    {samples.length > 0 && <>
      <label htmlFor={`${id}-point`}>Profilpunkt ansehen</label>
      <input id={`${id}-point`} type="range" min="0" max={samples.length - 1} step="1"
        value={selected} onChange={event => setSelected(Number(event.target.value))} />
      {current && <div className="profile-position" aria-live="polite">
        <p>Track {current.track}, Segment {current.segment} · {km(current.total_m)} km</p>
        <p>Höhe: {number(current.elevation_m, 'm')} · Steigung: {number(current.grade_pct, '%')}</p>
        <p>Breite {current.latitude_deg.toLocaleString('de-DE', { minimumFractionDigits: 5,
          maximumFractionDigits: 5 })}° · Länge {current.longitude_deg.toLocaleString('de-DE',
          { minimumFractionDigits: 5, maximumFractionDigits: 5 })}°</p>
      </div>}
    </>}
    </div>
    </div>
    {profile.preview_limited && <p className="hint">Vorschau reduziert: höchstens 2.000 Punkte
      und die ersten 100 Segmente. Distanz und Höhengewinn nutzen die vollständige Datei.</p>}
  </div>
}
