import { useEffect, useState } from 'react'
import useLiveSession from '../features/useLiveSession'
import useTrainingController from '../features/useTrainingController'
import GearControls from './GearControls'
import MediaIcon from './MediaIcon'
import WindowDialog from './WindowDialog'

const states = { connecting: 'Verbinden …', ready: 'Bereit', running: 'Training läuft', paused: 'Pausiert',
  finished: 'Beendet', fault: 'Fehler', disconnected: 'Getrennt' }

export default function PhoneRemote() {
  const feed = useLiveSession()
  const c = useTrainingController(null, feed)
  const { session, canControl, busy, stopping, fresh, dataStale, command } = c
  const [foreground, setForeground] = useState(() => ({ visible: !document.hidden, since: performance.now() }))
  const [confirmation, setConfirmation] = useState<string | null>(null)
  const { pauseFeed, resumeFeed } = feed
  useEffect(() => {
    function suspend() { pauseFeed(); setForeground({ visible: false, since: performance.now() }) }
    function restore() {
      if (document.hidden) { suspend(); return }
      setForeground({ visible: true, since: performance.now() })
      window.dispatchEvent(new Event('routeride-control-check'))
      resumeFeed()
    }
    document.addEventListener('visibilitychange', restore)
    window.addEventListener('pagehide', suspend)
    window.addEventListener('pageshow', restore)
    window.addEventListener('offline', suspend)
    window.addEventListener('online', restore)
    return () => {
      document.removeEventListener('visibilitychange', restore)
      window.removeEventListener('pagehide', suspend)
      window.removeEventListener('pageshow', restore)
      window.removeEventListener('offline', suspend)
      window.removeEventListener('online', restore)
    }
  }, [pauseFeed, resumeFeed])
  const connected = foreground.visible && !dataStale && feed.receivedAt !== null
    && feed.receivedAt >= foreground.since
  const blocked = !canControl || busy || !connected
  const start = session && ['ready', 'paused'].includes(session.state) && session.telemetry_ready && fresh
  const pause = session?.state === 'running'
  const stop = session && ['ready', 'running', 'paused'].includes(session.state)
  return <section className="phone-remote" aria-label="Trainingsfernsteuerung">
    <p role="status" className="remote-status">{!connected ? 'Verbindung wird geprüft … Training kann am PC weiterlaufen.'
      : session ? states[session.state] : 'Bitte die Fahrt am PC vorbereiten.'}</p>
    {!canControl && <p className="hint">Am PC die Steuerung freigeben, dann hier übernehmen.</p>}
    {c.error && <p role="alert" className="error">{c.error}</p>}
    <div className="remote-actions training-actions" aria-label="Training fernsteuern">
      <button data-control="play" disabled={blocked || !start} onClick={() => { void command(session?.state === 'paused' ? 'resume' : 'start') }}>
        <MediaIcon kind="play" /><span>{session?.state === 'paused' ? 'Fortsetzen' : 'Start'}</span>
      </button>
      <button data-control="pause" disabled={busy || !connected || !pause} onClick={() => { void command('pause') }}>
        <MediaIcon kind="pause" /><span>Pause</span>
      </button>
      <button data-control="stop" disabled={stopping || !connected || !stop} onClick={() => setConfirmation(session!.id)}>
        <MediaIcon kind="stop" /><span>Training beenden</span>
      </button>
    </div>
    {session && <GearControls view="shift" session={session}
      busy={blocked || confirmation !== null} stale={!connected}
      onShift={gear => { void command(undefined, gear) }} />}
    <p className="hint">Nur die Fahrt wird beendet. RouteRide und die Anzeige am PC bleiben geöffnet.</p>
    {confirmation !== null && confirmation === session?.id && stop && <WindowDialog title="Training beenden?"
      busy={stopping} onClose={() => setConfirmation(null)}>
      <p>Die Fahrt wird beendet und lokal gesichert. Der PC bleibt eingeschaltet.</p>
      {c.error && <p role="alert">{c.error}</p>}
      <div className="actions"><button disabled={stopping} onClick={() => setConfirmation(null)}>Abbrechen</button>
        <button disabled={stopping || !connected} onClick={() => {
          void command('stop').then(result => { if (result?.state === 'finished') setConfirmation(null) })
        }}>Training endgültig beenden</button></div>
    </WindowDialog>}
  </section>
}
