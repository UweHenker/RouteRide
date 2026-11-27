import { useEffect, useRef, useState } from 'react'
import { demoRequest, type DemoAction, type DemoState } from '../api/demo'

const labels = { disconnected: 'Getrennt', connected: 'Verbunden', fault: 'Verbindung verloren' }

export default function MockDemo() {
  const [demo, setDemo] = useState<DemoState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [grade, setGrade] = useState('3')
  const revision = useRef(0)
  const commanding = useRef(false)
  const mounted = useRef(false)

  useEffect(() => {
    mounted.current = true
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      const version = revision.current
      try {
        if (!commanding.current) {
          const result = await demoRequest(controller.signal)
          if (!controller.signal.aborted && version === revision.current) {
            setDemo(result)
            setError(null)
          }
        }
      } catch {
        if (!controller.signal.aborted && version === revision.current) {
          setError('Demo nicht erreichbar. Messwerte sind nicht aktuell. Verbindung wird erneut geprüft.')
        }
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(() => { void poll() }, 1000)
      }
    }
    void poll()
    return () => { mounted.current = false; controller.abort(); clearTimeout(timer) }
  }, [])

  async function command(action: DemoAction, value?: number) {
    if (commanding.current) return
    revision.current += 1
    commanding.current = true
    setBusy(true)
    setError(null)
    try {
      const result = await demoRequest(new AbortController().signal, action, value)
      if (mounted.current) setDemo(result)
    } catch (failure) {
      if (mounted.current) {
        setError(failure instanceof Error ? failure.message : 'Demo-Befehl fehlgeschlagen.')
      }
    } finally {
      commanding.current = false
      if (mounted.current) setBusy(false)
    }
  }

  const connected = demo?.state === 'connected' && !error
  function metric(value: number | null | undefined, unit: string, factor = 1) {
    if (!connected) return '—'
    return value == null ? 'Unbekannt' : `${(value * factor).toLocaleString('de-DE', {
      maximumFractionDigits: 1,
    })} ${unit}`
  }

  return (
    <section className="demo" aria-labelledby="demo-title">
      <div className="demo-heading">
        <div><p className="eyebrow">Ohne Hardware</p><h2 id="demo-title">MockTrainer-Demo</h2></div>
        <span className={connected ? 'badge online' : 'badge'} aria-live="polite">
          {error ? 'Daten nicht aktuell' : demo ? labels[demo.state] : 'Wird geladen …'}
        </span>
      </div>
      <p>Probiere den simulierten Trainer aus. Alle Messwerte sind Beispieldaten.</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="metrics">
        <div><span>Leistung</span><strong data-testid="power">{metric(demo?.power_w, 'W')}</strong></div>
        <div><span>Geschwindigkeit</span><strong>{metric(demo?.speed_mps, 'km/h', 3.6)}</strong></div>
        <div><span>Trittfrequenz</span><strong>{metric(demo?.cadence_rpm, 'rpm')}</strong></div>
      </div>
      <p className="sample-age">
        {demo?.sample_age_s == null ? 'Noch kein Messwert empfangen.'
          : `Letzter Messwert vor ${demo.sample_age_s.toFixed(1)} s · ${demo.sample_count} Messwerte`}
      </p>
      <div className="actions">
        <button disabled={busy || !demo || demo.state === 'connected'}
          onClick={() => { void command('connect') }}>Mock verbinden</button>
        <button className="secondary" disabled={busy || !demo || demo.state === 'disconnected'}
          onClick={() => { void command('disconnect') }}>Trennen</button>
      </div>
      <form onSubmit={event => {
        event.preventDefault()
        const value = Number(grade)
        if (grade.trim() === '' || !Number.isFinite(value) || value < -10 || value > 10) {
          setError('Bitte eine Steigung zwischen −10 und +10 % eingeben.')
          return
        }
        void command('simulation', value)
      }}>
        <label htmlFor="grade">Steigung vorgeben (%)</label>
        <div className="actions">
          <input id="grade" type="number" min="-10" max="10" step="0.5" value={grade}
            disabled={busy || !connected} onChange={event => setGrade(event.target.value)} />
          <button disabled={busy || !connected} type="submit">Steigung übernehmen</button>
        </div>
      </form>
      <p>Bestätigte Mock-Steigung: <strong data-testid="applied-grade">
        {demo?.grade_pct == null ? 'Keine Lastvorgabe' : `${demo.grade_pct} %`}
      </strong></p>
      <div className="actions">
        <button className="secondary" disabled={busy || !connected}
          onClick={() => { void command('stop') }}>Mock-Last stoppen</button>
        <button className="danger" disabled={busy || !connected}
          onClick={() => { void command('fault') }}>Verbindungsabbruch simulieren</button>
      </div>
      <p aria-live="polite">{busy ? 'Befehl wird ausgeführt …' : demo?.message}</p>
      <p className="hint">Die Steigung bestätigt eine Mock-Vorgabe. Die Skriptmesswerte ändern sich
        dadurch nicht. GPX-Training lässt sich im eigenen Trainingsbereich ausprobieren.</p>
    </section>
  )
}
