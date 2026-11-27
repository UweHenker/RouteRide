import { useEffect, useState } from 'react'
import { checkHealth } from './api/health'
import MockDemo from './components/MockDemo'
import PhysicsPreview from './components/PhysicsPreview'
import GPXImport from './components/GPXImport'
import TrainingPanel, { type TrainingCandidate } from './components/TrainingPanel'

type Status = 'loading' | 'ok' | 'error'

export default function App() {
  const [status, setStatus] = useState<Status>('loading')
  const [attempt, setAttempt] = useState(0)
  const [candidate, setCandidate] = useState<TrainingCandidate | null>(null)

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
      <p className="eyebrow">Deine Strecke. Dein Tempo.</p>
      <h1>RouteRide</h1>
      <p>Die Grundlage für Deine lokalen Indoor-Touren.</p>
      <section aria-labelledby="connection-title">
        <h2 id="connection-title">Verbindung</h2>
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
      {status === 'ok' && <>
        <GPXImport onSelectionChange={() => setCandidate(null)}
          onImported={(file, result) => setCandidate({ file, profile: result.profile })} />
        <TrainingPanel candidate={candidate} />
        <PhysicsPreview /><MockDemo />
      </>}
    </main>
  )
}
