import { useEffect, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { currentSession, prepareTraining, trainingAction,
  type TrainingAction, type TrainingSession } from '../api/sessions'

export interface TrainingCandidate { file: File; profile: RouteProfileData }
const labels = { disconnected: 'Getrennt', connecting: 'Verbindet', ready: 'Bereit',
  running: 'Training läuft', paused: 'Pausiert', finished: 'Beendet', fault: 'Fehler' }
const messages: Record<string, string> = {
  ready: 'MockTrainer verbunden. Frische Leistungswerte abwarten und ausdrücklich starten.',
  running: 'Training läuft mit simulierten Leistungswerten.',
  paused: 'Training pausiert. Fortschritt bleibt stehen; Fortsetzen startet aus dem Stillstand.',
  stopped: 'Training wurde beendet.',
  completed: 'Streckenziel erreicht.',
  missing_power: 'Leistungswert fehlt. Training pausiert; keine automatische Wiederaufnahme.',
  missing_grade: 'Steigung unbekannt. Training pausiert.',
  connection_lost: 'Mock-Verbindung unterbrochen. Bitte ein neues Training vorbereiten.',
  telemetry_lost: 'Keine gültigen Messwerte mehr empfangen. Bitte ein neues Training vorbereiten.',
  invalid_telemetry_time: 'Messwertzeit ungültig. Training wurde angehalten.',
  tick_gap: 'Messwertlücke zu groß. Es wurde keine Strecke nachgeholt.',
  command_failed: 'Lastvorgabe nicht bestätigt. Training wurde angehalten.',
  stop_failed: 'Stop wurde nicht bestätigt. Training im Fehlerzustand.',
  connection_failed: 'MockTrainer konnte nicht vorbereitet werden.',
  disconnect_failed: 'Trennen wurde nicht bestätigt. Training im Fehlerzustand.',
  action_cancelled: 'Trainingsaktion abgebrochen. Training wurde angehalten.',
}
const format = (value: number) => value.toLocaleString('de-DE', {
  minimumFractionDigits: 1, maximumFractionDigits: 1,
})

export default function TrainingPanel({ candidate }: { candidate: TrainingCandidate | null }) {
  const [session, setSession] = useState<TrainingSession | null | undefined>(undefined)
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [pollError, setPollError] = useState(false)
  const revision = useRef(0)
  const commanding = useRef(false)
  const mutation = useRef<AbortController | null>(null)
  const mounted = useRef(false)

  useEffect(() => {
    mounted.current = true
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      const version = revision.current
      try {
        if (!commanding.current) {
          const state = await currentSession(controller.signal)
          if (!controller.signal.aborted && version === revision.current) {
            setSession(state); setPollError(false)
          }
        }
      } catch {
        if (!controller.signal.aborted && version === revision.current) setPollError(true)
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(() => { void poll() }, 1000)
      }
    }
    void poll()
    return () => {
      mounted.current = false; controller.abort(); mutation.current?.abort(); clearTimeout(timer)
    }
  }, [])

  const options = candidate?.profile.segments.map(segment => ({
    segment, key: segment.track_index + ':' + segment.segment_index,
    trainable: segment.distance_m > 0 && segment.points.length >= 2
      && segment.points.every((p, i) => p.elevation_m !== null && p.grade_pct !== null
        && Math.abs(p.grade_pct) <= 100 && (i === 0 || !p.break_before)),
  })) ?? []
  const chosen = options.find(o => o.key === selected) ?? options.find(o => o.trainable)
  const active = session && !['finished', 'fault', 'disconnected'].includes(session.state)

  async function command(action?: TrainingAction) {
    if (commanding.current) return
    if (!action && (!candidate || !chosen?.trainable)) return
    if (action && !session) return
    commanding.current = true; revision.current += 1
    const controller = new AbortController()
    mutation.current = controller
    setBusy(true); setError(null)
    try {
      const state = action && session
        ? await trainingAction(session.id, action, controller.signal)
        : await prepareTraining(candidate!.file, chosen!.segment.track_index,
          chosen!.segment.segment_index, controller.signal)
      if (mounted.current) { setSession(state); setPollError(false) }
    } catch (failure) {
      if (mounted.current) setError(failure instanceof Error ? failure.message : 'Training nicht erreichbar.')
    } finally {
      commanding.current = false
      if (mutation.current === controller) mutation.current = null
      if (mounted.current) setBusy(false)
    }
  }

  return <section aria-labelledby="training-title" className="training-panel">
    <div className="demo-heading">
      <div><p className="eyebrow">Ohne Hardware</p><h2 id="training-title">GPX-Training mit MockTrainer</h2></div>
      <span className="badge" aria-live="polite">{pollError ? 'Daten nicht aktuell'
        : session ? labels[session.state] : session === null ? 'Noch kein Training' : 'Wird geladen …'}</span>
    </div>
    <p>Fahre einen ausgewählten GPX-Abschnitt mit simulierten 150 Watt ab.
      Jedes Segment wird einzeln gefahren; es werden keine Lücken verbunden.</p>
    {!candidate && <p>Bitte oben eine GPX-Datei einlesen, um ein neues Training vorzubereiten.</p>}
    {candidate && <div className="training-prepare">
      <label htmlFor="training-segment">Trainingsabschnitt</label>
      <select id="training-segment" value={chosen?.key ?? ''} disabled={busy || !!active}
        onChange={event => { setSelected(event.target.value); setError(null) }}>
        {options.map(option => <option key={option.key} value={option.key} disabled={!option.trainable}>
          Track {option.segment.track_index + 1}, Segment {option.segment.segment_index + 1}
          {' · ' + format(option.segment.distance_m) + ' m'}
          {!option.trainable ? ' · Profil nicht vollständig auswertbar' : ''}
        </option>)}
      </select>
      <button disabled={busy || !!active || pollError || session === undefined || !chosen?.trainable}
        onClick={() => { void command() }}>Mock-Training vorbereiten</button>
      {!chosen?.trainable && <p className="hint">Für dieses Training werden positive Segmentlänge
        und vollständige Höhen benötigt.</p>}
    </div>}
    {pollError && <p role="alert" className="error">Trainingszustand nicht erreichbar.
      Anzeigen sind nicht aktuell. Die Verbindung wird erneut geprüft.</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {session && <>
      <p className="training-route">Aktive Strecke: <strong>{session.route_name}</strong>
        {' · Track ' + (session.track_index + 1) + ', Segment ' + (session.segment_index + 1)}</p>
      <dl className="training-metrics">
        <div><dt>Gefahrene Distanz</dt><dd>{format(session.distance_m)} m</dd></div>
        <div><dt>Restdistanz</dt><dd>{format(session.remaining_m)} m</dd></div>
        <div><dt>Trainingszeit</dt><dd>{format(session.elapsed_s)} s</dd></div>
        <div><dt>Virtuelle Geschwindigkeit</dt><dd>{format(session.speed_mps * 3.6)} km/h</dd></div>
      </dl>
      <progress aria-label="Streckenfortschritt" value={session.distance_m} max={session.length_m} />
      <p aria-live="polite">{messages[session.reason] ?? labels[session.state]}</p>
      {session.stop_confirmed === false && <p className="error">Stop wurde nicht bestätigt.</p>}
      <div className="actions">
        <button disabled={busy || pollError || session.state !== 'ready' || !session.telemetry_ready}
          onClick={() => { void command('start') }}>Training starten</button>
        <button className="secondary" disabled={busy || session.state !== 'running'}
          onClick={() => { void command('pause') }}>Pause</button>
        <button disabled={busy || pollError || session.state !== 'paused' || !session.telemetry_ready}
          onClick={() => { void command('resume') }}>Fortsetzen</button>
        <button className="secondary" disabled={busy || !['ready', 'running', 'paused'].includes(session.state)}
          onClick={() => { void command('stop') }}>Training beenden</button>
        <button className="danger" disabled={busy || !['ready', 'running', 'paused'].includes(session.state)}
          onClick={() => { void command('fault') }}>Trainingsverbindung unterbrechen</button>
      </div>
    </>}
    <p className="hint">Nur MockTrainer, keine reale Hardware. Die Beispielmasse beträgt 85 kg.
      Training läuft im Backend auch bei geschlossenem Browser weiter. Session und Strecke
      werden beim Serverneustart verworfen.</p>
  </section>
}
