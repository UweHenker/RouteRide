import { useEffect, useState, type ReactNode } from 'react'
import { trainingProfile, type TrainingSession } from '../api/sessions'
import type { RouteProfileData } from '../api/routes'
import ElevationProfile from './ElevationProfile'
import RouteMap from './RouteMap'
import { comparisonAppearance, comparisonState } from '../features/comparisonAppearance'
import { usePlaceEntries, usePlaceSign } from '../features/usePlaceSigns'

// During a ride the map sits next to `aside` (metrics and controls); the elevation profile spans the full
// application width below both (#163). Without a session `fallback` takes the map's place. The layout is
// the same in both cases, so `aside` stays mounted when a ride is prepared or ends (it holds e.g. the
// Zwift Click connection).
export default function TrainingProfile({ session, stale, aside, fallback }: {
  session: TrainingSession | null; stale: boolean; aside?: ReactNode; fallback?: ReactNode
}) {
  const [loaded, setLoaded] = useState<{ id: string; profile: RouteProfileData } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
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
  const reference = session && !stale && session.original.status === 'available' ? session.original : null
  const state = session ? comparisonState(session, stale) : 'unavailable'
  const appearance = comparisonAppearance[state]
  const comparison = reference && reference.distance_m !== null ? {
    distance_m: reference.distance_m, elevation_m: reference.elevation_m } : undefined
  const status = !session ? fallback : profile ? null : failed === id ? <p role="alert" className="error">Trainingsprofil konnte nicht geladen werden.
      {' '}<button className="secondary" onClick={() => { setFailed(null); setAttempt(v => v + 1) }}>
        Profil erneut laden</button></p> : <p>Trainingsprofil wird geladen …</p>
  return <div className="training-profile">
    <div className="ride-layout">
    <div className="ride-route">
    {profile && session ? <div className="route-visuals">
      <RouteMap profile={profile} live comparisonState={state} position={stale ? undefined : session}
        distance_m={stale ? undefined : session.distance_m} sign={sign}
        comparison={reference && reference.latitude_deg !== null && reference.longitude_deg !== null
          ? { latitude_deg: reference.latitude_deg, longitude_deg: reference.longitude_deg } : undefined} />
      </div> : status}
    </div>
    {aside}
    </div>
    {profile && session && <>
      <div className="route-visuals ride-elevation">
      <div className="elevation-view">
      <h4>Höhenprofil</h4>
      <ElevationProfile profile={profile} compact wide live position={stale ? undefined : {
        distance_m: session.distance_m, elevation_m: session.elevation_m }} comparison={comparison} comparisonState={state} />
      </div>
      </div>
      {profile.preview_limited && <p className="hint">Profilvorschau auf höchstens 2.000 Punkte reduziert.
        Der Positionsmarker stammt aus der vollständigen serverseitigen Berechnung.</p>}
      <p className="comparison-legend"><span className="legend-training" style={{ color: appearance.color }}>●</span> Training: {appearance.label}
        {' · '}<span className="legend-original">◆</span> Originalfahrt bei gleicher aktiver Trainingszeit (gelb)</p>
      {places.status === 'failed' ? <p className="hint place-sign-hint">Ortsschilder nicht verfügbar: Ortsdaten
        von OpenStreetMap konnten nicht geladen werden{places.error ? ` – ${places.error}` : ''}. Das Training läuft unverändert.
        {' '}<button type="button" className="secondary" onClick={places.retry}>Ortsdaten erneut laden</button></p>
        : places.status !== 'unavailable' && <p className="hint place-sign-hint">Ortsschilder: Ortsnamen kommen aus
        OpenStreetMap (Overpass). Dabei werden IP-Adresse und grobe Kartenbereiche entlang der Strecke übermittelt,
        nicht die Streckendatei. Geladene Ortsdaten bleiben für spätere Fahrten gespeichert.{places.status === 'loading' ? ' Ortsdaten werden geladen …' : ''}</p>}
      {session.original.status !== 'available' && <p className="hint">
        {session.original.status === 'missing_time'
          ? 'Originalfahrt nicht vergleichbar: GPX-Zeitstempel fehlen.'
          : 'Originalfahrt nicht vergleichbar: GPX-Zeitstempel sind nicht streng aufsteigend.'}
        {' '}Es wird kein Vergleichspunkt erfunden.</p>}
    </>}
  </div>
}
