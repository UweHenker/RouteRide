import { useEffect, useId, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { comparisonAppearance, type ComparisonState } from '../features/comparisonAppearance'
import { profilePath } from '../features/profilePath'
import { gradeClass, type ProfileRange } from '../features/profileWindow'

export interface ProfilePosition { distance_m: number; elevation_m: number | null }
// Chart units: the plot is 800 units wide by default. `wide` (#163, full application width) keeps the
// height in units fixed and widens the plot instead, so text and line width stay at their usual size.
const DEFAULT_WIDTH = 800
const WIDE_HEIGHT = 200
const LEFT = 65
const km = (m: number, digits: number) => (m / 1000).toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + ' km'

/** Elevation profile of a route. `range` shows only a window of it, e.g. the next kilometre (#205); the
 * ridden part up to `position` is drawn emphasised, climbs in the window are marked by grade class. */
export default function ElevationProfile({ profile, position, comparison, live = false, compact = false, wide = false, comparisonState = 'unavailable', range }: {
  profile: RouteProfileData; position?: ProfilePosition; comparison?: ProfilePosition; live?: boolean; compact?: boolean; wide?: boolean
  comparisonState?: ComparisonState; range?: ProfileRange
}) {
  const id = useId()
  const clipId = 'profile-clip-' + id.replace(/[^a-zA-Z0-9_-]/g, '')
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
  const from = range ? range.from_m : 0
  const to = range ? Math.max(range.from_m + 1, range.to_m) : Math.max(1, profile.distance_m)
  const right = chartWidth - 45
  const located = profile.segments.flatMap(s => s.points.map(point => ({ ...point, at_m: s.offset_m + point.distance_m })))
  // In a window the height axis fits the window, so a climb ahead stays visible.
  const inWindow = range ? located.filter(p => p.at_m >= from - 1 && p.at_m <= to + 1) : located
  const heights = inWindow.flatMap(p => p.elevation_m === null ? [] : [p.elevation_m])
  const within = (distance: number) => !range || (distance >= from && distance <= to)
  if (position?.elevation_m != null && within(position.distance_m)) heights.push(position.elevation_m)
  if (comparison?.elevation_m != null && within(comparison.distance_m)) heights.push(comparison.elevation_m)
  const low = heights.length ? Math.floor(Math.min(...heights) / 10) * 10 : 0
  const high = heights.length ? Math.max(low + 10, Math.ceil(Math.max(...heights) / 10) * 10) : 10
  const x = (distance: number) => LEFT + (right - LEFT) * (distance - from) / (to - from)
  const bottom = chartHeight - 45
  const y = (height: number) => bottom - (bottom - 35) * (height - low) / (high - low)
  const paths = profile.segments.map(segment => profilePath(segment.points.map(point => ({
    x: x(segment.offset_m + point.distance_m),
    y: point.elevation_m === null ? null : y(point.elevation_m), breakBefore: point.break_before,
  }))))
  // Climbs ahead (#205): only in a window, from the smoothed grades of the profile.
  const climbs = range ? profile.segments.flatMap(segment => segment.points.slice(1).flatMap((point, index) => {
    const previous = segment.points[index]
    const kind = gradeClass(point.grade_pct)
    const start = segment.offset_m + previous.distance_m, end = segment.offset_m + point.distance_m
    if ((kind !== 'climb' && kind !== 'steep') || point.break_before || previous.elevation_m === null
      || point.elevation_m === null || end < from || start > to) return []
    return [{ key: `${segment.segment_index}-${index}`, kind, d: `M${x(start)},${y(previous.elevation_m)} L${x(end)},${y(point.elevation_m)}` }]
  })) : []
  const ridden = position ? Math.min(Math.max(x(position.distance_m), LEFT), right) : null
  return <figure className="elevation-chart">
    <svg ref={svg} viewBox={`0 0 ${chartWidth} ${chartHeight}`} role="img" aria-labelledby={`${id}-title ${id}-desc`}>
      <title id={`${id}-title`}>{live ? 'Live-Höhenprofil des Trainingsabschnitts' : 'Höhenprofil der importierten Strecke'}{range ? ' · Vorschau' : ''}</title>
      <desc id={`${id}-desc`}>Distanz in Kilometern, Höhe in Metern. Segmentgrenzen und fehlende
        Höhen werden nicht verbunden. Glättungsfenster: {profile.smoothing_window_m} Meter.
        {live && ' Kreis markiert Training, Raute die Originalfahrt bei gleicher Trainingszeit.'}
        {range && ` Ausschnitt von ${km(from, 2)} bis ${km(to, 2)}; Anstiege ab 3 % sind hervorgehoben.`}</desc>
      <defs><clipPath id={clipId}><rect x={LEFT} y="0" width={Math.max(0, right - LEFT)} height={chartHeight} /></clipPath></defs>
      <path d={`M${LEFT},30 V${bottom} H${right}`} className="profile-axis" />
      <text x="5" y="40">{high} m</text><text x="5" y={bottom}>{low} m</text>
      <text x={LEFT} y={chartHeight - 15}>{range ? km(from, 2) : '0 km'}</text>
      <text x={right} y={chartHeight - 15} textAnchor="end">{km(range ? to : profile.distance_m, 2)}</text>
      {!heights.length && <text x={(LEFT + right) / 2} y={(bottom + 35) / 2} textAnchor="middle" className="profile-missing">Keine Höhenangaben</text>}
      <g clipPath={range ? `url(#${clipId})` : undefined}>
        {ridden !== null && ridden > LEFT && <rect x={LEFT} y={30} width={ridden - LEFT} height={bottom - 30} className="profile-ridden-area" />}
        {paths.map((path, index) => <path key={index} d={path} className="profile-line" />)}
        {climbs.map(climb => <path key={climb.key} d={climb.d} className={`profile-grade profile-grade-${climb.kind}`} />)}
      </g>
      {position && position.elevation_m !== null && within(position.distance_m) && <circle
        cx={x(position.distance_m)} cy={y(position.elevation_m)} r={live ? 8 : 5} data-distance-m={position.distance_m}
        style={live ? { fill: comparisonAppearance[comparisonState].color } : undefined}
        className={live ? 'profile-marker live-profile-marker' : 'profile-marker'} />}
      {comparison && comparison.elevation_m !== null && within(comparison.distance_m) && <rect
        x={x(comparison.distance_m) - 5} y={y(comparison.elevation_m) - 5} width="10" height="10" data-distance-m={comparison.distance_m}
        transform={`rotate(45 ${x(comparison.distance_m)} ${y(comparison.elevation_m)})`}
        className="original-profile-marker" />}
    </svg>
  </figure>
}
