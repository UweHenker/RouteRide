import { useEffect, useId, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { comparisonAppearance, type ComparisonState } from '../features/comparisonAppearance'
import { profilePath } from '../features/profilePath'

export interface ProfilePosition { distance_m: number; elevation_m: number | null }
// Chart units: the plot is 800 units wide by default. `wide` (#163, full application width) keeps the
// height in units fixed and widens the plot instead, so text and line width stay at their usual size.
const DEFAULT_WIDTH = 800
const WIDE_HEIGHT = 200
export default function ElevationProfile({ profile, position, comparison, live = false, compact = false, wide = false, comparisonState = 'unavailable' }: {
  profile: RouteProfileData; position?: ProfilePosition; comparison?: ProfilePosition; live?: boolean; compact?: boolean; wide?: boolean; comparisonState?: ComparisonState
}) {
  const id = useId()
  const svg = useRef<SVGSVGElement | null>(null)
  const [chartHeight, setChartHeight] = useState(wide ? WIDE_HEIGHT : 260)
  const [chartWidth, setChartWidth] = useState(DEFAULT_WIDTH)
  useEffect(() => {
    if (!svg.current || typeof ResizeObserver !== 'function') return
    const observer = new ResizeObserver(entries => {
      const { width, height } = entries[0].contentRect
      if (!(width > 0 && height > 0)) return
      if (wide) setChartWidth(Math.max(DEFAULT_WIDTH, Math.round(WIDE_HEIGHT * width / height)))
      else setChartHeight(Math.max(compact ? 110 : 260, Math.round(DEFAULT_WIDTH * height / width)))
    })
    observer.observe(svg.current)
    return () => observer.disconnect()
  }, [compact, wide])
  const right = chartWidth - 45
  const points = profile.segments.flatMap(s => s.points)
  const heights = points.flatMap(p => p.elevation_m === null ? [] : [p.elevation_m])
  if (position?.elevation_m !== null && position?.elevation_m !== undefined) heights.push(position.elevation_m)
  if (comparison?.elevation_m !== null && comparison?.elevation_m !== undefined) heights.push(comparison.elevation_m)
  const low = heights.length ? Math.floor(Math.min(...heights) / 10) * 10 : 0
  const high = heights.length ? Math.max(low + 10, Math.ceil(Math.max(...heights) / 10) * 10) : 10
  const x = (distance: number) => 65 + (right - 65) * distance / Math.max(1, profile.distance_m)
  const bottom = chartHeight - 45
  const y = (height: number) => bottom - (bottom - 35) * (height - low) / (high - low)
  const paths = profile.segments.map(segment => profilePath(segment.points.map(point => ({
    x: x(segment.offset_m + point.distance_m),
    y: point.elevation_m === null ? null : y(point.elevation_m), breakBefore: point.break_before,
  }))))
  return <figure className="elevation-chart">
    <svg ref={svg} viewBox={`0 0 ${chartWidth} ${chartHeight}`} role="img" aria-labelledby={`${id}-title ${id}-desc`}>
      <title id={`${id}-title`}>{live ? 'Live-Höhenprofil des Trainingsabschnitts' : 'Höhenprofil der importierten Strecke'}</title>
      <desc id={`${id}-desc`}>Distanz in Kilometern, Höhe in Metern. Segmentgrenzen und fehlende
        Höhen werden nicht verbunden. Glättungsfenster: {profile.smoothing_window_m} Meter.
        {live && ' Kreis markiert Training, Raute die Originalfahrt bei gleicher Trainingszeit.'}</desc>
      <path d={`M65,30 V${bottom} H${right}`} className="profile-axis" />
      <text x="5" y="40">{high} m</text><text x="5" y={bottom}>{low} m</text>
      <text x="65" y={chartHeight - 15}>0 km</text>
      <text x={right} y={chartHeight - 15} textAnchor="end">{(profile.distance_m / 1000).toLocaleString('de-DE',
        { minimumFractionDigits: 2, maximumFractionDigits: 2 })} km</text>
      {paths.map((path, index) => <path key={index} d={path} className="profile-line" />)}
      {position && position.elevation_m !== null && <circle
        cx={x(position.distance_m)} cy={y(position.elevation_m)} r={live ? 8 : 5} data-distance-m={position.distance_m}
        style={live ? { fill: comparisonAppearance[comparisonState].color } : undefined}
        className={live ? 'profile-marker live-profile-marker' : 'profile-marker'} />}
      {comparison && comparison.elevation_m !== null && <rect
        x={x(comparison.distance_m) - 5} y={y(comparison.elevation_m) - 5} width="10" height="10" data-distance-m={comparison.distance_m}
        transform={`rotate(45 ${x(comparison.distance_m)} ${y(comparison.elevation_m)})`}
        className="original-profile-marker" />}
    </svg>
    <figcaption>Höhenprofil und Steigung über {profile.smoothing_window_m} m geglättet.
      {' '}Die Linie wird zusätzlich weich gezeichnet; Höhendaten und Fahrphysik bleiben unverändert.
      Segmentgrenzen und fehlende Höhen bleiben getrennt. Höhengewinn aus Originalhöhen.</figcaption>
  </figure>
}
