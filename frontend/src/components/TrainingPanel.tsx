import { useEffect, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { prepareTraining, prepareSavedTraining, trainingAction, trainingGear, configureGearbox, configureLoadMode,
  type TrainingAction, type LoadMode, type GearSelection, type GearConfiguration, type TrainingSession } from '../api/sessions'

import useLiveSession from '../features/useLiveSession'
import TrainingProfile from './TrainingProfile'
import GearControls from './GearControls'
import SessionSettings from './SessionSettings'
import LoadControls from './LoadControls'
import { LIVE_TIMEOUT_MS } from '../api/live'
import { useAccess } from '../features/accessContext'

export type TrainingCandidate = { profile: RouteProfileData } & (
  { file: File; routeId?: never } | { routeId: string; file?: never }
)
const labels = { disconnected: 'Getrennt', connecting: 'Verbindet', ready: 'Bereit',
  running: 'Training läuft', paused: 'Pausiert', finished: 'Beendet', fault: 'Fehler' }
const messages: Record<string, string> = {
  ready: 'MockTrainer verbunden. Frische Leistungswerte abwarten und ausdrücklich starten.',
  running: 'Training läuft mit simulierten Leistungswerten.',
  paused: 'Training pausiert. Fortschritt bleibt stehen; Fortsetzen startet aus dem Stillstand.',
  stopped: 'Training wurde beendet.',
  completed: 'Streckenziel erreicht.',
  missing_power: 'Leistungswert fehlt. Training pausiert; keine automatische Wiederaufnahme.',
  missing_cadence: 'Kadenz fehlt. Mocklast-Training pausiert; keine automatische Wiederaufnahme.',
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
const kilometres = (metres: number) => (metres / 1000).toLocaleString('de-DE', {
  minimumFractionDigits: 3, maximumFractionDigits: 3,
}) + ' km'
const duration = (seconds: number) => {
  const whole = Math.floor(seconds)
  return [Math.floor(whole / 3600), Math.floor(whole % 3600 / 60), whole % 60]
    .map(value => String(value).padStart(2, '0')).join(':')
}

export default function TrainingPanel({ candidate, feed }: {
  candidate: TrainingCandidate | null; feed: ReturnType<typeof useLiveSession>
}) {
  const { canControl } = useAccess()
  const { session, stale: feedStale, receivedAt, publish, pauseFeed, resumeFeed } = feed
  const [now, setNow] = useState(() => performance.now())
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const commanding = useRef(false)
  const mutation = useRef<AbortController | null>(null)
  const mounted = useRef(false)

  useEffect(() => {
    mounted.current = true
    const timer = setInterval(() => setNow(performance.now()), 500)
    return () => {
      mounted.current = false; mutation.current?.abort(); clearInterval(timer)
    }
  }, [])

  const localAge = receivedAt === null ? 0 : Math.max(0, now - receivedAt) / 1000
  const dataStale = feedStale || (receivedAt !== null && localAge * 1000 > LIVE_TIMEOUT_MS)
  const sampleAge = session?.sample_age_s === null || session?.sample_age_s === undefined
    ? null : session.sample_age_s + localAge
  const fresh = !dataStale && sampleAge !== null && session
    && sampleAge <= session.sample_timeout_s
  const metric = (value: number | null, unit: string, sensor = false) =>
    dataStale || (sensor && !fresh) || value === null ? 'Unbekannt' : format(value) + ' ' + unit

  const options = candidate?.profile.segments.map(segment => ({
    segment, key: segment.track_index + ':' + segment.segment_index,
    trainable: segment.distance_m > 0 && segment.points.length >= 2
      && segment.points.every((p, i) => p.elevation_m !== null && p.grade_pct !== null
        && Math.abs(p.grade_pct) <= 100 && (i === 0 || !p.break_before)),
  })) ?? []
  const chosen = options.find(o => o.key === selected) ?? options.find(o => o.trainable)
  const active = session && !['finished', 'fault', 'disconnected'].includes(session.state)

  async function command(action?: TrainingAction, gear?: GearSelection, configuration?: GearConfiguration, mode?: LoadMode) {
    if (!canControl || commanding.current) return
    const preparing = !action && !gear && !configuration && !mode
    if (preparing && (!candidate || !chosen?.trainable)) return
    if (!preparing && !session) return
    commanding.current = true; pauseFeed()
    const controller = new AbortController()
    mutation.current = controller
    setBusy(true); setError(null)
    try {
      let state: TrainingSession
      if (mode && session) state = await configureLoadMode(session.id, mode, controller.signal)
      else if (gear && session) state = await trainingGear(session.id, gear, controller.signal)
      else if (configuration && session) state = await configureGearbox(session.id, configuration, controller.signal)
      else if (action && session) state = await trainingAction(session.id, action, controller.signal)
      else if (candidate!.file) state = await prepareTraining(candidate!.file, chosen!.segment.track_index,
        chosen!.segment.segment_index, controller.signal)
      else state = await prepareSavedTraining(candidate!.routeId!, chosen!.segment.track_index,
        chosen!.segment.segment_index, controller.signal)
      if (mounted.current) publish(state)
    } catch (failure) {
      if (mounted.current) setError(failure instanceof Error ? failure.message : 'Training nicht erreichbar.')
    } finally {
      commanding.current = false
      if (mutation.current === controller) mutation.current = null
      if (mounted.current) { setBusy(false); resumeFeed() }
    }
  }

  return <section aria-labelledby="training-title" className="training-panel">
    <div className="demo-heading">
      <div><p className="eyebrow">Ohne Hardware</p><h2 id="training-title">GPX-Training mit MockTrainer</h2></div>
      <span className="badge" aria-live="polite">{dataStale ? 'Daten nicht aktuell'
        : session ? labels[session.state] : session === null ? 'Noch kein Training' : 'Wird geladen …'}</span>
    </div>
    <p>Fahre einen ausgewählten GPX-Abschnitt mit simulierten 150 Watt ab.
      Jedes Segment wird einzeln gefahren; es werden keine Lücken verbunden.</p>
    {!candidate && <p>Bitte oben eine GPX-Datei einlesen oder eine Strecke aus der Bibliothek wählen.</p>}
    {candidate && <div className="training-prepare">
      <label htmlFor="training-segment">Trainingsabschnitt</label>
      <select id="training-segment" value={chosen?.key ?? ''} disabled={!canControl || busy || !!active}
        onChange={event => { setSelected(event.target.value); setError(null) }}>
        {options.map(option => <option key={option.key} value={option.key} disabled={!option.trainable}>
          Track {option.segment.track_index + 1}, Segment {option.segment.segment_index + 1}
          {' · ' + format(option.segment.distance_m) + ' m'}
          {!option.trainable ? ' · Profil nicht vollständig auswertbar' : ''}
        </option>)}
      </select>
      <button disabled={!canControl || busy || !!active || dataStale || session === undefined || !chosen?.trainable}
        onClick={() => { void command() }}>Mock-Training vorbereiten</button>
      {!chosen?.trainable && <p className="hint">Für dieses Training werden positive Segmentlänge
        und vollständige Höhen benötigt.</p>}
    </div>}
    {dataStale && <p role="alert" className="error">Trainingszustand nicht erreichbar.
      Anzeigen sind nicht aktuell. Die Verbindung wird erneut geprüft. Das Training kann im Backend weiterlaufen; Pause oder Beenden versuchen.</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {session && <>
      <p className="training-route">Aktive Strecke: <strong>{session.route_name}</strong>
        {' · Track ' + (session.track_index + 1) + ', Segment ' + (session.segment_index + 1)}</p>
      {!dataStale && <progress aria-label="Streckenfortschritt" value={session.distance_m} max={session.length_m} />}
      <p aria-live="polite">{messages[session.reason] ?? labels[session.state]}</p>
      {session.stop_confirmed === false && <p className="error">Stop wurde nicht bestätigt.</p>}
      <div className="actions">
        <button disabled={!canControl || busy || dataStale || session.state !== 'ready' || (!session.telemetry_ready || !fresh)}
          onClick={() => { void command('start') }}>Training starten</button>
        <button className="secondary" disabled={!canControl || busy || session.state !== 'running'}
          onClick={() => { void command('pause') }}>Pause</button>
        <button disabled={!canControl || busy || dataStale || session.state !== 'paused' || (!session.telemetry_ready || !fresh)}
          onClick={() => { void command('resume') }}>Fortsetzen</button>
        <button className="secondary" disabled={!canControl || busy || !['ready', 'running', 'paused'].includes(session.state)}
          onClick={() => { void command('stop') }}>Training beenden</button>
        <button className="danger" disabled={!canControl || busy || !['ready', 'running', 'paused'].includes(session.state)}
          onClick={() => { void command('fault') }}>Trainingsverbindung unterbrechen</button>
      </div>
      {session.recording_status === 'error' && <p role="alert">Trainingsaufzeichnung ist unvollständig. Bitte lokalen Speicher prüfen.</p>}
      <p>Historie: {{ disabled: 'Nicht eingerichtet', not_started: 'Beginnt beim Trainingsstart', recording: 'Aufzeichnung läuft', saved: 'Gespeichert', error: 'Speicherfehler' }[session.recording_status]}.</p>
      <SessionSettings settings={session.settings} />
      <LoadControls session={session} busy={busy} stale={dataStale}
        onMode={mode => { void command(undefined, undefined, undefined, mode) }} />
      <GearControls key={session.id} session={session} busy={busy} stale={dataStale}
        onShift={selection => { void command(undefined, selection) }}
        onConfigure={config => { void command(undefined, undefined, config) }} />
      <TrainingProfile session={session} stale={dataStale} />
      <dl className="training-metrics">
        <div><dt>Gefahrene Distanz</dt><dd>{dataStale ? 'Unbekannt' : kilometres(session.distance_m)}</dd></div>
        <div><dt>Restdistanz</dt><dd>{dataStale ? 'Unbekannt' : kilometres(session.remaining_m)}</dd></div>
        <div><dt>Trainingszeit</dt><dd>{dataStale ? 'Unbekannt' : duration(session.elapsed_s)}</dd></div>
        <div><dt>Virtuelle Geschwindigkeit</dt><dd>{metric(session.speed_mps * 3.6, 'km/h')}</dd></div>
        <div><dt>Leistung</dt><dd>{metric(session.power_w, 'W', true)}</dd></div>
        <div><dt>Trittfrequenz</dt><dd>{metric(session.cadence_rpm, 'U/min', true)}</dd></div>
        <div><dt>Trainer-Geschwindigkeit</dt><dd>{metric(session.trainer_speed_mps === null
          ? null : session.trainer_speed_mps * 3.6, 'km/h', true)}</dd></div>
        <div><dt>Streckensteigung</dt><dd>{metric(session.grade_pct, '%')}</dd></div>
        <div><dt>Bestätigte Mock-Steigung</dt><dd>{session.load.mode === 'simulation' ? metric(session.applied_grade_pct, '%') : 'Nicht aktiv (Mocklast)'}</dd></div>
        <div><dt>Aktuelle Höhe</dt><dd>{metric(session.elevation_m, 'm')}</dd></div>
        <div><dt>Messwertalter</dt><dd>{sampleAge === null ? 'Unbekannt' : format(sampleAge) + ' s'}
          {sampleAge !== null && !fresh ? ' (veraltet)' : ''}</dd></div>
      </dl>
      <p className="hint">Virtuelle Geschwindigkeit berechnet den Streckenfortschritt.
        Trainer-Geschwindigkeit ist ein eigener simulierter Sensorwert.</p>
    </>}
    <p className="hint">Nur MockTrainer, keine reale Hardware. Die verwendeten Einstellungen sind je Trainingseinheit fest.
      Training läuft im Backend auch bei geschlossenem Browser weiter. Die aktive Einheit
      wird beim Serverneustart beendet. Gestartete Fahrten bleiben in der Historie erhalten.</p>
  </section>
}
