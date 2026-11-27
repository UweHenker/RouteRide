import { useEffect, useState } from 'react'
import { trainingProfile, type TrainingSession } from '../api/sessions'
import type { RouteProfileData } from '../api/routes'
import ElevationProfile from './ElevationProfile'
import RouteMap from './RouteMap'

export default function TrainingProfile({ session, stale }: { session: TrainingSession; stale: boolean }) {
  const [loaded, setLoaded] = useState<{ id: string; profile: RouteProfileData } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const id = session.id
  useEffect(() => {
    const controller = new AbortController()
    void trainingProfile(id, controller.signal).then(profile => {
      if (!controller.signal.aborted) setLoaded({ id, profile })
    }).catch(() => { if (!controller.signal.aborted) setFailed(id) })
    return () => controller.abort()
  }, [id, attempt])
  const profile = loaded?.id === id ? loaded.profile : null
  const reference = !stale && session.original.status === 'available' ? session.original : null
  const comparison = reference && reference.distance_m !== null ? {
    distance_m: reference.distance_m, elevation_m: reference.elevation_m } : undefined
  return <div className="training-profile">
    <h3>Live-Strecke: Karte und Höhenprofil</h3>
    {profile ? <>
      <div className="route-visuals">
      <RouteMap profile={profile} live position={stale ? undefined : session}
        comparison={reference && reference.latitude_deg !== null && reference.longitude_deg !== null
          ? { latitude_deg: reference.latitude_deg, longitude_deg: reference.longitude_deg } : undefined} />
      <div className="elevation-view">
      <h4>Live-Höhenprofil</h4>
      <ElevationProfile profile={profile} live position={stale ? undefined : {
        distance_m: session.distance_m, elevation_m: session.elevation_m }} comparison={comparison} />
      </div>
      </div>
      {profile.preview_limited && <p className="hint">Profilvorschau auf höchstens 2.000 Punkte reduziert.
        Der Positionsmarker stammt aus der vollständigen serverseitigen Berechnung.</p>}
      <p className="hint">Gold zeigt das aktuelle Training, Blau die aufgezeichnete Originalfahrt
        bei gleicher aktiver Trainingszeit. Pause hält beide Punkte an.</p>
      {session.original.status !== 'available' && <p className="hint">
        {session.original.status === 'missing_time'
          ? 'Originalfahrt nicht vergleichbar: GPX-Zeitstempel fehlen.'
          : 'Originalfahrt nicht vergleichbar: GPX-Zeitstempel sind nicht streng aufsteigend.'}
        {' '}Es wird kein blauer Vergleichspunkt erfunden.</p>}
      {session.original.status === 'available' && <p>
        Originalfahrt: {stale ? 'Unbekannt (Daten veraltet)' :
          session.original.distance_m?.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' m'}
        {!stale && session.original.finished ? ' · Original-Ziel erreicht' : ''}</p>}
    </> : failed === id ? <p role="alert" className="error">Trainingsprofil konnte nicht geladen werden.
      {' '}<button className="secondary" onClick={() => { setFailed(null); setAttempt(v => v + 1) }}>
        Profil erneut laden</button></p> : <p>Trainingsprofil wird geladen …</p>}
  </div>
}
