import { useId, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import RouteMap from './RouteMap'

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
  const low = heights.length ? Math.floor(Math.min(...heights) / 10) * 10 : 0
  const high = heights.length ? Math.max(low + 10, Math.ceil(Math.max(...heights) / 10) * 10) : 10
  const x = (distance: number) => 65 + 690 * distance / Math.max(1, profile.distance_m)
  const y = (height: number) => 215 - 180 * (height - low) / (high - low)
  const paths = profile.segments.map(segment => {
    let connected = false
    return segment.points.map(point => {
      if (point.elevation_m === null) { connected = false; return '' }
      const command = connected && !point.break_before ? 'L' : 'M'
      connected = true
      return `${command}${x(segment.offset_m + point.distance_m)},${y(point.elevation_m)}`
    }).join(' ')
  })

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
    <figure>
      <svg viewBox="0 0 800 260" role="img" aria-labelledby={`${id}-title ${id}-desc`}>
        <title id={`${id}-title`}>Höhenprofil der importierten Strecke</title>
        <desc id={`${id}-desc`}>Distanz in Kilometern, Höhe in Metern. Segmentgrenzen und fehlende
          Höhen werden nicht verbunden. Glättungsfenster: {profile.smoothing_window_m} Meter.</desc>
        <path d="M65,30 V215 H755" className="profile-axis" />
        <text x="5" y="40">{high} m</text><text x="5" y="215">{low} m</text>
        <text x="65" y="245">0 km</text>
        <text x="755" y="245" textAnchor="end">{km(profile.distance_m)} km</text>
        {paths.map((path, index) => <path key={index} d={path} className="profile-line" />)}
        {samples.map((point, index) => point.elevation_m !== null && <circle key={index}
          cx={x(point.total_m)} cy={y(point.elevation_m)} r="2" className="profile-sample" />)}
        {current && current.elevation_m !== null && <circle
          cx={x(current.total_m)} cy={y(current.elevation_m)} r="5" className="profile-marker" />}
      </svg>
      <figcaption>Höhenprofil und Steigung über {profile.smoothing_window_m} m geglättet.
        Segmentgrenzen und fehlende Höhen bleiben getrennt. Höhengewinn aus Originalhöhen.</figcaption>
    </figure>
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
