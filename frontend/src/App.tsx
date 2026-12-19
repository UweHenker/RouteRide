import { useEffect, useRef, useState } from 'react'
import { checkHealth } from './api/health'
import TrainingWorkspace from './components/TrainingWorkspace'
import WindowDialog from './components/WindowDialog'
import { APPLICATION_EXITED_EVENT, HEALTH_INTERVAL_MS, HEALTH_TIMEOUT_MS, MISSED_CHECKS_FOR_OUTAGE } from './features/backendWatch'
import { programVersion } from './features/programVersion'

type Status = 'loading' | 'ok' | 'error'

export default function App() {
  const [status, setStatus] = useState<Status>('loading')
  // Once the backend answered, the workspace stays mounted during an outage (no lost state).
  const [reached, setReached] = useState(false)
  const [dismissed, setDismissed] = useState(false)
  const [checking, setChecking] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const exited = useRef(false)
  const [left, setLeft] = useState(false)
  const missed = useRef(0)

  useEffect(() => {
    const leave = () => { exited.current = true; setLeft(true) }
    window.addEventListener(APPLICATION_EXITED_EVENT, leave)
    return () => window.removeEventListener(APPLICATION_EXITED_EVENT, leave)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    async function check(explicit: boolean) {
      if (exited.current || controller.signal.aborted) return
      if (explicit) setChecking(true)
      const request = new AbortController()
      const abort = () => request.abort()
      controller.signal.addEventListener('abort', abort)
      const timeout = window.setTimeout(abort, HEALTH_TIMEOUT_MS)
      try {
        await checkHealth(request.signal)
        if (controller.signal.aborted) return
        missed.current = 0
        setStatus('ok'); setReached(true); setDismissed(false)
      } catch {
        if (controller.signal.aborted || exited.current) return
        missed.current += 1
        // At start or after "Erneut verbinden" one failure is enough; while riding a short hiccup is not.
        setStatus(current => explicit || current !== 'ok' || missed.current >= MISSED_CHECKS_FOR_OUTAGE ? 'error' : current)
      } finally {
        window.clearTimeout(timeout)
        controller.signal.removeEventListener('abort', abort)
        if (explicit && !controller.signal.aborted) setChecking(false)
      }
      if (!controller.signal.aborted) timer = window.setTimeout(() => { void check(false) }, HEALTH_INTERVAL_MS)
    }
    void check(true)
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [attempt])

  const offline = status === 'error' && !left
  const retry = () => { missed.current = 0; setAttempt(value => value + 1) }
  return (
    <main>
      {!reached && <h1>RouteRide</h1>}
      {offline && dismissed && <p role="alert" className="error backend-offline">
        RouteRide-Backend nicht erreichbar. Bitte RouteRide über das Startmenü neu starten.{' '}
        <button disabled={checking} onClick={retry}>Erneut verbinden</button></p>}
      {reached && <TrainingWorkspace />}
      {offline && !dismissed && <WindowDialog title="RouteRide-Backend nicht erreichbar" onClose={() => setDismissed(true)}>
        <div className="backend-offline-dialog" role="alert">
          <p>Die Verbindung zum RouteRide-Programm auf diesem PC ist unterbrochen.
            {reached && ' Eine laufende Fahrt wird nicht automatisch fortgesetzt.'}</p>
          <p><strong>Bitte RouteRide neu starten:</strong> dieses Browserfenster schließen und RouteRide über das Startmenü öffnen.</p>
          <p>Läuft RouteRide noch, kannst du die Verbindung erneut prüfen.</p>
          <button disabled={checking} onClick={retry}>{checking ? 'Wird geprüft …' : 'Erneut verbinden'}</button>
        </div>
      </WindowDialog>}
      <footer className="build-status" aria-label="Programmversion">
        Version {programVersion}
      </footer>
    </main>
  )
}
