import { useEffect, useState } from 'react'
import { checkHealth } from './api/health'
import TrainingWorkspace from './components/TrainingWorkspace'
import AccessGate from './components/AccessGate'
import { programVersion } from './features/programVersion'

type Status = 'loading' | 'ok' | 'error'

export default function App() {
  const [status, setStatus] = useState<Status>('loading')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const timeout = window.setTimeout(() => controller.abort(), 5000)
    void checkHealth(controller.signal)
      .then(() => { if (active) setStatus('ok') })
      .catch(() => { if (active) setStatus('error') })
      .finally(() => window.clearTimeout(timeout))
    return () => { active = false; window.clearTimeout(timeout); controller.abort() }
  }, [attempt])

  return (
    <main>
      {status !== 'ok' && <h1>RouteRide</h1>}
      {status === 'ok' && <AccessGate><TrainingWorkspace /></AccessGate>}
      <section aria-labelledby="connection-title" className="connection-summary">
        <a href="/remote.html">iPhone-Fernsteuerung</a>
        <h2 id="connection-title" className="sr-only">Verbindung</h2>
        <p role="status" aria-live="polite">
          {status === 'loading' && 'Backend wird geprüft …'}
          {status === 'ok' && 'Backend erreichbar'}
          {status === 'error' && 'Backend nicht erreichbar. Bitte prüfe, ob es gestartet ist.'}
        </p>
        <button
          disabled={status === 'loading'}
          onClick={() => { setStatus('loading'); setAttempt(value => value + 1) }}
        >
          Erneut prüfen
        </button>
      </section>
      <footer className="build-status" aria-label="Programmversion">
        Version {programVersion}
      </footer>
    </main>
  )
}
