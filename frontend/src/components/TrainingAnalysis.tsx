import { useEffect, useState } from 'react'
import { loadAnalysis, type RecordedMetric, type TrainingAnalysis as Analysis } from '../api/analysis'
import { trainerLabels } from '../api/trainers'
const number = (v: number) => v.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const metric = (value: number | null, unit: string) => value === null ? 'Unbekannt' : number(value) + ' ' + unit
const whole = (v: number) => Math.round(v).toLocaleString('de-DE')
/** Active training time as h:mm:ss (#176). */
const clock = (seconds: number) => {
  const total = Math.round(seconds)
  return `${Math.floor(total / 3600)}:${String(Math.floor(total % 3600 / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}
const statuses = { completed: 'Ziel erreicht', stopped: 'Manuell beendet', fault: 'Mit Fehler beendet', interrupted: 'Unterbrochen', recording_error: 'Aufzeichnung unvollständig' }
export default function TrainingAnalysis({ sessionId }: { sessionId: string }) {
  return <AnalysisContent key={sessionId} sessionId={sessionId} />
}
function AnalysisContent({ sessionId }: { sessionId: string }) {
  const [result, setResult] = useState<Analysis | null>(null), [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(true), [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    loadAnalysis(sessionId, controller.signal).then(value => { if (!controller.signal.aborted) setResult(value) })
      .catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Bilanz nicht verfügbar.') })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [sessionId, attempt])
  const data = result?.session_id === sessionId ? result : null
  const coverage = (m: RecordedMetric) => <small className="analysis-coverage">Erfasst: {number(m.measured_s)} s{m.coverage_pct !== null ? ' · ' + number(m.coverage_pct) + ' % der aktiven Zeit' : ''}</small>
  return <section aria-label="Trainingsbilanz" className="training-analysis"><h3>Trainingsbilanz</h3>
    {busy && <p role="status">Bilanz wird aus den gespeicherten Messwerten berechnet. Speicherung wird abgewartet …</p>}
    {error && <p role="alert">{error}</p>}
    {data && !busy && <>
      <p>{statuses[data.status]} · {trainerLabels[data.trainer_type]} · Aktive Trainingszeit: {number(data.active_s)} s.</p>
      {['mock', 'ble_test', 'ble_simulation'].includes(data.trainer_type) && <p>Die Bilanz enthält simulierte Messwerte.</p>}
      {data.recording_incomplete && <p role="alert">Aufzeichnung unvollständig. Die Bilanz berücksichtigt nur die verfügbaren gültigen Messwerte.</p>}
      <section aria-label="Zusammenfassung" className="ride-summary">
        <dl className="training-metrics summary-metrics">
          <div><dt>Trainingszeit</dt><dd>{clock(data.active_s)}</dd></div>
          <div><dt>Distanz</dt><dd>{number(data.distance_m / 1000)} km</dd></div>
          <div><dt>Ø Geschwindigkeit</dt><dd>{metric(data.average_speed_mps === null ? null : data.average_speed_mps * 3.6, 'km/h')}</dd></div>
          <div><dt>Höhenmeter</dt><dd>{data.ascent_m === null ? 'Unbekannt' : whole(data.ascent_m) + ' m'}</dd></div>
          <div><dt>Ø Trittfrequenz</dt><dd>{data.cadence.average === null ? 'Unbekannt' : whole(data.cadence.average) + ' U/min'}</dd></div>
        </dl>
        <a className="history-download summary-pdf" href={`/api/v1/history/${encodeURIComponent(sessionId)}/summary.pdf`} download>Als PDF speichern</a>
      </section>
      <dl className="training-metrics analysis-metrics">
        <div><dt>Durchschnittsleistung</dt><dd>{metric(data.power.average, 'W')}</dd>{coverage(data.power)}</div>
        <div><dt>Mittlere Trittfrequenz</dt><dd>{metric(data.cadence.average, 'U/min')}</dd>{coverage(data.cadence)}</div>
        <div><dt>Durchschnittspuls</dt><dd>{metric(data.heart_rate.average, 'bpm')}</dd>{coverage(data.heart_rate)}</div>
        <div><dt>Maximalpuls</dt><dd>{metric(data.max_heart_rate_bpm, 'bpm')}</dd><small>Gültige Messwerte im aktiven Training</small></div>
        <div><dt>Mechanische Arbeit (erfasst)</dt><dd>{metric(data.work_kj, 'kJ')}</dd>{coverage(data.power)}</div>
      </dl>
      <p>Durchschnittswerte sind zeitgewichtet. Pausen werden ausgeschlossen; fehlende Werte und Lücken werden nicht als Null ergänzt. 0 W beim Ausrollen zählt mit. Die Arbeit beschreibt die erfasste mechanische Energie.</p>
    </>}
    <button disabled={busy} onClick={() => { setBusy(true); setError(null); setResult(null); setAttempt(n => n + 1) }}>Bilanz erneut laden</button>
  </section>
}
