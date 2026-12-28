import { useEffect, useState, type ReactNode } from 'react'
import { AHEAD_SPAN_M, aheadSummary, previewRange, PREVIEW_SPAN_M } from '../features/profileWindow'
import { trainingProfile, type TrainingSession } from '../api/sessions'
import type { RouteProfileData } from '../api/routes'
import ElevationProfile from './ElevationProfile'
import RouteMap from './RouteMap'
import { comparisonAppearance, comparisonState } from '../features/comparisonAppearance'
import { usePlaceEntries, usePlaceSign, useSignpost, useSignpostEntries } from '../features/usePlaceSigns'

// Performance cockpit (#203, ADR 0051): map and elevation profile on the left, `aside` (comparison, live
// values, gearbox) on the right. Without a session `fallback` takes the map's place. The layout is the same
// in both cases, so `aside` stays mounted when a ride is prepared or ends. The profile shows the
// whole route or the next kilometre (#205); both only read the profile.
const germanDate = (iso: string) => iso.split('-').reverse().join('.')
const signed = (v: number, digits: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits })
export default function TrainingProfile({ session, stale, aside, fallback, curveZoom = false }: {
  session: TrainingSession | null; stale: boolean; aside?: ReactNode; fallback?: ReactNode; curveZoom?: boolean
}) {
  const [loaded, setLoaded] = useState<{ id: string; profile: RouteProfileData } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [preview, setPreview] = useState(false)
  const id = session?.id ?? null
  useEffect(() => {
    if (id === null) return
    const controller = new AbortController()
    void trainingProfile(id, controller.signal).then(profile => {
      if (!controller.signal.aborted) setLoaded({ id, profile })
    }).catch(() => { if (!controller.signal.aborted) setFailed(id) })
    return () => controller.abort()
  }, [id, attempt])
  const profile = session && loaded?.id === id ? loaded.profile : null
  const places = usePlaceEntries(profile)
  const sign = usePlaceSign(places.entries, places.country, session && !stale ? session.distance_m : undefined)
  const signposts = useSignpostEntries(profile)
  const shownSignpost = useSignpost(signposts.entries, session && !stale ? session.distance_m : undefined)
  const signpost = shownSignpost ? { ...shownSignpost, country: places.country } : null
  const reference = session && !stale && session.original.status === 'available' ? session.original : null
  const state = session ? comparisonState(session, stale) : 'unavailable'
  const appearance = comparisonAppearance[state]
  const comparison = reference && reference.distance_m !== null ? {
    distance_m: reference.distance_m, elevation_m: reference.elevation_m } : undefined
  const status = !session ? fallback : profile ? null : failed === id ? <p role="alert" className="error">Trainingsprofil konnte nicht geladen werden.
      {' '}<button className="secondary" onClick={() => { setFailed(null); setAttempt(v => v + 1) }}>
        Profil erneut laden</button></p> : <p>Trainingsprofil wird geladen …</p>
  const position = stale || !session ? undefined : session.distance_m
  const range = profile && preview ? previewRange(profile.distance_m, position ?? 0) : undefined
  const ahead = profile && position !== undefined ? aheadSummary(profile, position, AHEAD_SPAN_M) : null
  const nextKm = profile && position !== undefined && preview ? aheadSummary(profile, position, PREVIEW_SPAN_M) : null
  const metres = (v: number | null | undefined) => v === null || v === undefined ? '—' : Math.round(v).toLocaleString('de-DE') + ' m'
  return <div className="training-profile">
    <div className="ride-layout">
    <div className="ride-route">
    {profile && session ? <div className="route-visuals">
      <RouteMap profile={profile} live comparisonState={state} position={stale ? undefined : session}
        distance_m={stale ? undefined : session.distance_m} sign={sign} signpost={signpost}
        curveZoom={curveZoom} phase={session.state === 'running' ? 'riding' : session.state === 'paused' ? 'paused' : 'over'}
        speed_mps={session.speed_mps * (session.simulation_speed ?? 1)}
        comparison={reference && reference.latitude_deg !== null && reference.longitude_deg !== null
          ? { latitude_deg: reference.latitude_deg, longitude_deg: reference.longitude_deg } : undefined} />
      </div> : status}
    {profile && session && <div className="route-visuals ride-elevation">
      <div className="elevation-view">
      <div className="card-heading"><h4 className="card-title">Höhenprofil</h4>
        <div className="segmented" role="group" aria-label="Höhenprofil-Ansicht">
          <button type="button" aria-pressed={!preview} onClick={() => setPreview(false)}>Gesamt</button>
          <button type="button" aria-pressed={preview} onClick={() => setPreview(true)}>Nächste 1 km</button>
        </div></div>
      <ElevationProfile profile={profile} compact wide live range={range} position={stale ? undefined : {
        distance_m: session.distance_m, elevation_m: session.elevation_m }} comparison={comparison} comparisonState={state} />
      <dl className="profile-facts">
        <div><dt>Höhe</dt><dd>{stale ? '—' : metres(session.elevation_m)}</dd></div>
        {preview ? <div><dt>Nächster km</dt><dd>{nextKm && nextKm.ascent_m !== null
          ? `+${Math.round(nextKm.ascent_m)} / −${Math.round(nextKm.descent_m ?? 0)} Hm` : '—'}</dd></div>
          : <div><dt>Anstieg gesamt</dt><dd>{metres(profile.ascent_m)}{profile.ascent_m !== null && !profile.ascent_complete ? ' (unvollständig)' : ''}</dd></div>}
        <div><dt>Steigung in {Math.round(ahead?.span_m ?? AHEAD_SPAN_M)} m</dt><dd>{ahead?.grade_pct === null || ahead?.grade_pct === undefined ? '—' : signed(ahead.grade_pct, 1) + ' %'}</dd></div>
      </dl>
      </div>
      </div>}
    </div>
    {aside}
    </div>
    {profile && session && <>
      {profile.preview_limited && <p className="hint">Profilvorschau auf höchstens 2.000 Punkte reduziert.
        Der Positionsmarker stammt aus der vollständigen serverseitigen Berechnung.</p>}
      <p className="comparison-legend"><span className="legend-training" style={{ color: appearance.color }}>●</span> Training: {appearance.label}
        {' · '}<span className="legend-original">◆</span> Originalfahrt bei gleicher aktiver Trainingszeit (gelb)</p>
      {places.status === 'failed' ? <p className="hint place-sign-hint">Ortsschilder nicht verfügbar: Ortsdaten
        von OpenStreetMap konnten nicht geladen werden{places.error ? ` – ${places.error}` : ''}. Das Training läuft unverändert.
        {places.retryInS !== null && ` Neuer Versuch automatisch in ${places.retryInS} s.`}
        {' '}<button type="button" className="secondary" onClick={places.retry}>Ortsdaten erneut laden</button></p>
        : places.offline ? <p className="hint place-sign-hint">Ortsschilder und Wegweiser: Daten von OpenStreetMap
        (© OpenStreetMap-Mitwirkende, ODbL), mit RouteRide installiert, Datenstand {germanDate(places.offline.date)}.
        Es wird nichts übertragen. Wegweiser zeigen Straßenziele, soweit sie in OpenStreetMap erfasst sind.</p>
        : places.status !== 'unavailable' && <p className="hint place-sign-hint">Ortsschilder: Ortsnamen kommen aus
        OpenStreetMap (Overpass). Dabei werden IP-Adresse und grobe Kartenbereiche entlang der Strecke übermittelt,
        nicht die Streckendatei. Geladene Ortsdaten bleiben für spätere Fahrten gespeichert.{places.status === 'loading' ? ' Ortsdaten werden geladen …' : ''}
        {' '}Wegweiser zeigen Straßenziele, soweit sie in OpenStreetMap erfasst sind.</p>}
      {signposts.status === 'failed' && <p className="hint place-sign-hint">Wegweiser nicht verfügbar: Straßenziele
        von OpenStreetMap konnten nicht geladen werden{signposts.error ? ` – ${signposts.error}` : ''}. Das Training läuft unverändert.
        {signposts.retryInS !== null && ` Neuer Versuch automatisch in ${signposts.retryInS} s.`}
        {' '}<button type="button" className="secondary" onClick={signposts.retry}>Wegweiser erneut laden</button></p>}
      {session.original.status !== 'available' && <p className="hint">
        {session.original.status === 'missing_time'
          ? 'Originalfahrt nicht vergleichbar: GPX-Zeitstempel fehlen.'
          : 'Originalfahrt nicht vergleichbar: GPX-Zeitstempel sind nicht streng aufsteigend.'}
        {' '}Es wird kein Vergleichspunkt erfunden.</p>}
    </>}
  </div>
}
