import { useEffect, useState } from 'react'
import { trainingProfile, type TrainingSession } from '../api/sessions'
import type { RouteProfileData } from '../api/routes'
import ElevationProfile from './ElevationProfile'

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
  return <div className="training-profile">
    <h3>Live-Höhenprofil</h3>
    {profile ? <>
      <ElevationProfile profile={profile} live position={stale ? undefined : {
        distance_m: session.distance_m, elevation_m: session.elevation_m }} />
      {profile.preview_limited && <p className="hint">Profilvorschau auf höchstens 2.000 Punkte reduziert.
        Der Positionsmarker stammt aus der vollständigen serverseitigen Berechnung.</p>}
      <p className="hint">Gold zeigt die Trainingsposition im gewählten Segment.
        Die obere Karte zeigt weiterhin die manuelle Profilpunktauswahl.</p>
    </> : failed === id ? <p role="alert" className="error">Trainingsprofil konnte nicht geladen werden.
      {' '}<button className="secondary" onClick={() => { setFailed(null); setAttempt(v => v + 1) }}>
        Profil erneut laden</button></p> : <p>Trainingsprofil wird geladen …</p>}
  </div>
}
