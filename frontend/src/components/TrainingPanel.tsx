import { startPermission } from '../features/startPermission'
import TrainerLoadStatus from './TrainerLoadStatus'
import MediaIcon from './MediaIcon'
import TrainingAnalysis from './TrainingAnalysis'
import DataBackup from './DataBackup'
import TrainerDiagnostics from './TrainerDiagnostics'
import TrainerSelection from './TrainerSelection'
import { preferredTrainer, recordTrainerInteraction, scanTrainers, trainerLabels, type TrainerChoice } from '../api/trainers'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type useLiveSession from '../features/useLiveSession'
import useTrainingController, { type TrainingCandidate } from '../features/useTrainingController'
import useComparisonTrend, { trendAppearance } from '../features/useComparisonTrend'
import { trainerPreparationMessage } from '../features/trainerPreparation'
import { exitApplication, saveTraining } from '../api/application'
import { APPLICATION_EXITED_EVENT } from '../features/backendWatch'
import TrainingProfile from './TrainingProfile'
import { programVersion } from '../features/programVersion'
import useNow from '../features/useNow'
import RouteMap from './RouteMap'
import ElevationProfile from './ElevationProfile'
import ClickControl from './ClickControl'
import GearControls from './GearControls'
import TrainingSettings from './TrainingSettings'
import WindowDialog from './WindowDialog'
import TrainingHistory from './TrainingHistory'
import type { ResumeControl } from './TrainingWorkspace'

export type { TrainingCandidate } from '../features/useTrainingController'
const labels = { disconnected: 'Getrennt', connecting: 'Verbindet', ready: 'Bereit',
  running: 'Training läuft', paused: 'Pausiert', finished: 'Beendet', fault: 'Fehler' }
const messages: Record<string, string> = {
  completed: 'Streckenziel erreicht.',
  stopped: 'Training wurde beendet.',
  ready: 'Trainer verbunden. Kurz in die Pedale treten, bis ein aktueller Leistungswert erscheint.',
  missing_power: 'Leistungswert fehlt. Training pausiert; keine automatische Wiederaufnahme.',
  coasting: 'Ausrollen: Fahrt läuft weiter; langsames Treten ist keine Pause.',
  missing_cadence: 'Kadenzmesswert fehlt. Training pausiert; keine automatische Wiederaufnahme.',
  missing_grade: 'Steigung unbekannt. Training pausiert.',
  connection_lost: 'Trainerverbindung unterbrochen. Bitte ein neues Training vorbereiten.',
  telemetry_lost: 'Keine gültigen Messwerte mehr empfangen. Bitte ein neues Training vorbereiten.',
  invalid_telemetry_time: 'Messwertzeit ungültig. Training wurde angehalten.',
  tick_gap: 'Messwertlücke zu groß. Es wurde keine Strecke nachgeholt.',
  command_failed: 'Lastvorgabe nicht bestätigt. Training wurde angehalten.',
  stop_failed: 'Stop wurde nicht bestätigt. Training im Fehlerzustand.',
  connection_failed: 'Trainer konnte nicht vorbereitet werden.',
  disconnect_failed: 'Trennen wurde nicht bestätigt. Training im Fehlerzustand.',
  action_cancelled: 'Trainingsaktion abgebrochen. Training wurde angehalten.',
}
const format = (v: number) => v.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const kilometres = (m: number, digits = 3) => (m / 1000).toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + ' km'
const arrivalClock = (ms: number) => new Date(ms).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) + ' Uhr'
const duration = (s: number) => [Math.floor(s / 3600), Math.floor(s / 60) % 60, Math.floor(s) % 60].map(v => String(v).padStart(2, '0')).join(':')

export default function TrainingPanel({ candidate, feed, importContent, resume }: {
  candidate: TrainingCandidate | null; feed: ReturnType<typeof useLiveSession>; importContent?: ReactNode
  resume?: ResumeControl
}) {
  const [trainerId, setTrainerId] = useState<string | null | undefined>(null)
  const [usedTrainerId, setUsedTrainerId] = useState<string | null>(null)
  const [trainerBusy, setTrainerBusy] = useState(false)
  const [preferred, setPreferred] = useState<string | null>(null)
  const [manual, setManual] = useState(false)
  const [scanMode, setScanMode] = useState<TrainerChoice['kind']>('ble_gear')
  const [explicitMode, setExplicitMode] = useState(false)
  const [search, setSearch] = useState<{
    id: string | null; foundAt: number; devices: TrainerChoice[]; error?: string
  } | null>(null)
  const [searchRevision, setSearchRevision] = useState(0)
  const attempted = useRef<TrainingCandidate | null>(null)
  // The prepare button only appears in the quick start after an automatic preparation failed.
  const [prepareFailed, setPrepareFailed] = useState<TrainingCandidate | null>(null)
  const retried = useRef<TrainingCandidate | null>(null)
  const quickStart = (preferred !== null || explicitMode) && !manual
  const c = useTrainingController(candidate, feed, (quickStart ? search?.id : trainerId) ?? null)
  const { session, busy, stopping, dataStale, fresh, options, chosen, active, command } = c
  const trend = useComparisonTrend(session, dataStale)
  const now = useNow()
  const trendStyle = trendAppearance[trend]
  const [window, setWindow] = useState<'import' | 'history' | 'settings' | 'analysis' |
    'diagnostics' | 'stop' | 'exit' | null>(null)
  const [stopSessionId, setStopSessionId] = useState<string | null>(null)
  const [maintenance, setMaintenance] = useState(false)
  const [saving, setSaving] = useState(false)
  const [exiting, setExiting] = useState(false)
  const [ended, setEnded] = useState<boolean | null>(null)
  const [notice, setNotice] = useState<{ id: string; text: string } | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const saveRequest = useRef<AbortController | null>(null)
  const exitRequest = useRef<AbortController | null>(null)
  const currentId = useRef(session?.id)
  // #176: a ride that ends while this page watches it (Stop or route goal) opens its summary once.
  const rideState = useRef<{ id: string; state: string } | null>(null)
  useEffect(() => {
    const before = rideState.current
    rideState.current = session ? { id: session.id, state: session.state } : null
    if (session?.state === 'finished' && before?.id === session.id && ['running', 'paused'].includes(before.state)
      && !['disabled', 'not_started'].includes(session.recording_status)) {
      setWindow(current => current === null || current === 'stop' ? 'analysis' : current)
    }
  }, [session])
  useEffect(() => { currentId.current = session?.id }, [session?.id])
  useEffect(() => () => { saveRequest.current?.abort(); exitRequest.current?.abort() }, [])
  useEffect(() => {
    const controller = new AbortController()
    void preferredTrainer(controller.signal).then(name => {
      if (!controller.signal.aborted) setPreferred(name)
    }).catch(() => { /* The manual workflow stays available if settings are unreachable. */ })
    return () => controller.abort()
  }, [])

  const canSearch = quickStart && !active && session !== undefined && !dataStale
  // Issue: open the route import right after start, while trainer and Click are searched.
  const importOpened = useRef(false)
  useEffect(() => {
    if (!quickStart || session === undefined || active || candidate || importOpened.current) return
    const open = setTimeout(() => {
      importOpened.current = true
      recordTrainerInteraction('import_opened'); setWindow(current => current ?? 'import')
    }, 0)
    return () => clearTimeout(open)
  }, [quickStart, session, active, candidate])
  useEffect(() => {
    if (!canSearch) return
    const controller = new AbortController()
    void scanTrainers(scanMode, controller.signal).then(devices => {
      if (controller.signal.aborted) return
      const matches = preferred && scanMode !== 'ble_test'
        ? devices.filter(device => device.name === preferred) : devices
      setSearch({
        id: matches.length === 1 ? matches[0].id : null,
        foundAt: performance.now(), devices,
        error: matches.length === 1 ? undefined : matches.length === 0
          ? `${preferred ?? 'Trainer'} nicht gefunden. Trainer einschalten und erneut suchen.`
          : `Mehrere Geräte heißen ${preferred}. Bitte den Trainer manuell wählen.`,
      })
    }).catch(error => {
      if (controller.signal.aborted) return
      setSearch({ id: null, foundAt: 0, devices: [],
        error: error instanceof Error ? error.message : 'Trainersuche fehlgeschlagen.' })
    })
    return () => controller.abort()
  }, [canSearch, preferred, scanMode, searchRevision])

  function searchAgain() {
    attempted.current = null
    setSearch(null)
    setSearchRevision(value => value + 1)
  }

  useEffect(() => {
    if (!canSearch || busy || !candidate || !chosen?.trainable || !search?.id ||
        attempted.current === candidate || (window !== null && window !== 'import')) return
    if (performance.now() - search.foundAt >= 100_000) {
      const retry = setTimeout(searchAgain, 0)
      return () => clearTimeout(retry)
    }
    attempted.current = candidate
    void command().then(state => {
      if (state?.state === 'ready') {
        setSearch(null)
        setWindow(null)
      } else if (retried.current !== candidate && (!state || state.reason === 'connection_failed' || state.reason.startsWith('ftms_link_') || state.reason === 'ftms_feature_read_failed')) {
        retried.current = candidate
        searchAgain()
      } else {
        setPrepareFailed(candidate)
      }
    })
  }, [busy, candidate, canSearch, chosen?.trainable, command, search, window])

  async function save() {
    if (!session || saveRequest.current) return
    const id = session.id, controller = new AbortController()
    saveRequest.current = controller; setSaving(true); setNotice(null); setFailure(null)
    try {
      await saveTraining(id, controller.signal)
      if (!controller.signal.aborted && currentId.current === id) setNotice({ id, text: 'Aktueller Trainingsstand wurde lokal gespeichert.' })
    } catch (e) { if (!controller.signal.aborted && currentId.current === id) setFailure(e instanceof Error ? e.message : 'Speichern fehlgeschlagen.') }
    finally { if (!controller.signal.aborted) setSaving(false); if (saveRequest.current === controller) saveRequest.current = null }
  }
  async function quit() {
    if (busy || exitRequest.current || session === undefined || dataStale) return
    const controller = new AbortController()
    exitRequest.current = controller; setExiting(true); setFailure(null); feed.pauseFeed()
    try {
      const stoppedServer = await exitApplication(session?.id ?? null, controller.signal)
      if (!controller.signal.aborted) {
        globalThis.dispatchEvent(new Event(APPLICATION_EXITED_EVENT)); setEnded(stoppedServer); setWindow(null)
      }
    } catch (e) {
      if (!controller.signal.aborted) { setFailure(e instanceof Error ? e.message : 'Beenden fehlgeschlagen.'); feed.resumeFeed() }
    } finally { if (!controller.signal.aborted) setExiting(false); if (exitRequest.current === controller) exitRequest.current = null }
  }
  if (ended !== null) return <section className="ended-screen"><h1>RouteRide</h1><h2>Anwendung beendet</h2>
    <p>Die laufende Fahrt wurde kontrolliert beendet und die Aufzeichnung gesichert. Du kannst dieses Browserfenster schließen.</p>
    {!ended && <p>Der separat gestartete Entwicklungsserver läuft noch. Beende ihn im Terminal mit Ctrl+C.</p>}</section>
  const hasAnalysis = session && ['finished', 'fault', 'disconnected'].includes(session.state)
    && !['disabled', 'not_started'].includes(session.recording_status)
  const physicalGears = session?.trainer_type === 'ble_gear'
  const preparationFailure = session?.state === 'fault' ? trainerPreparationMessage(session.reason) : undefined
  const unavailable = dataStale || !session
  const metric = (v: number | null | undefined, unit: string, sensor = false) =>
    unavailable || (sensor && !fresh) || v === null || v === undefined ? 'Unbekannt' : format(v) + ' ' + unit
  // #175/#188: the average stands below the current value in the same cell; it stays readable while values are missing.
  const average = (v: number | null | undefined, unit: string, label: string) => unavailable || v === null || v === undefined ? null
    : <span className="metric-average" title={label}> <abbr title={label} aria-label="Durchschnitt">Ø</abbr> {format(v)} {unit}</span>
  // #189: wall-clock arrival from the expected remaining riding time.
  const arrival = unavailable ? 'Unbekannt' : session.remaining_m <= 0 ? 'Ziel erreicht'
    : session.expected_remaining_s === null || session.expected_remaining_s === undefined ? 'Unbekannt'
      : arrivalClock(now + session.expected_remaining_s * 1000)
  const original = !dataStale && session?.original.status === 'available' ? session.original.distance_m : null
  const delta = original !== null && original !== undefined && session ? session.distance_m - original : null
  const distance = (v: number | null | undefined) => unavailable || v === null || v === undefined ? 'Unbekannt' : kilometres(v, 1)
  const savedNotice = notice && session && notice.id === session.id ? notice.text : null
  const start = startPermission({ session, busy, exiting, dataStale, fresh: !!fresh })
  const canPrepare = !trainerBusy && !busy && !active && !dataStale && session !== undefined
    && (quickStart ? !!search?.id : trainerId !== undefined) && !!chosen?.trainable
  function prepareSelected() {
    if (!canPrepare) return
    if (quickStart && search && performance.now() - search.foundAt >= 100_000) {
      searchAgain()
      return
    }
    attempted.current = candidate
    const result = command()
    if (!quickStart && trainerId) { setUsedTrainerId(trainerId); setTrainerId(undefined) }
    void result.then(s => {
      if (s?.state === 'ready') { setTrainerId(null); setSearch(null); setWindow(null) }
      else if (quickStart) searchAgain()
    })
  }

  // Messwerte, Steuerung und Trainerstatus: neben der Karte; das Höhenprofil liegt in der Fahrt darunter über die volle Breite (#163).
  const controls = <>
      <div className="ride-controls">
      <dl className="training-metrics main-metrics">
        <div><dt>Gefahrene Distanz</dt><dd>{distance(session?.distance_m)}</dd></div>
        <div><dt>Restdistanz</dt><dd>{distance(session?.remaining_m)}</dd></div>
        <div><dt>Trainingszeit</dt><dd>{unavailable ? 'Unbekannt' : duration(session.elapsed_s)}</dd></div>
        <div><dt>Geschwindigkeit</dt><dd><span className="metric-strong">{metric(session ? session.speed_mps * 3.6 : null, 'km/h')}</span>
          {average(session?.average_speed_mps === null || session?.average_speed_mps === undefined ? null : session.average_speed_mps * 3.6, 'km/h', 'Durchschnittsgeschwindigkeit seit Trainingsbeginn')}</dd></div>
        <div className="metric-below-average"><dt>Steigung</dt><dd>{metric(session?.grade_pct, '%')}</dd></div>
        <div className="metric-below-average"><dt>Höhe</dt><dd>{metric(session?.elevation_m, 'm')}</dd></div>
        <div><dt>Gefahrene Distanz der Originalfahrt</dt><dd>{distance(original)}</dd></div>
        <div><dt>Abstand zur Originalfahrt</dt><dd>{delta === null ? 'Unbekannt' : (delta > 0 ? '+' : delta < 0 ? '−' : '') + kilometres(Math.abs(delta), 2)}
          {delta !== null && <span className="comparison-trend" role="img" aria-label={trendStyle.label}
            title={trendStyle.label} style={{ color: trendStyle.color }}>
            {trend === 'improving' || trend === 'worsening' ? <>
              <span className="sr-only" aria-hidden="true">{trendStyle.arrow}</span>
              <svg viewBox="0 0 24 28" aria-hidden="true" focusable="false">
                <path d="M12 1 24 13H17V27H7V13H0Z" fill="currentColor"
                  transform={trend === 'worsening' ? 'rotate(180 12 14)' : undefined} />
              </svg>
            </> : trendStyle.arrow}</span>}
          {delta !== null && <span className="comparison-label">{delta > 0 ? 'Vorsprung' : delta < 0 ? 'Rückstand' : 'Gleichauf'}</span>}</dd></div>
        <div className="metric-arrival" title="Uhrzeit der Ankunft im Ziel, an das eigene Tempo angepasst; mit Zeitstempeln der Originalfahrt geht der Rest der Strecke ein. Pausen verschieben die Ankunft."><dt>Erwartete Ankunft</dt><dd>{arrival}</dd></div>
        <div><dt>Trittfrequenz</dt><dd>{metric(session?.cadence_rpm, 'U/min', true)}</dd></div>
        <div><dt>Leistung</dt><dd><span className="metric-strong">{metric(session?.power_w, 'W', true)}</span>
          {average(session?.average_power_w, 'W', 'Durchschnittsleistung seit Trainingsbeginn')}</dd></div>
        <div className="metric-below-average"><dt>Herzfrequenz</dt><dd>{metric(session?.heart_rate_bpm, 'bpm', true)}</dd></div>
        <div title="Modellschätzung bei gleicher aktiver Trainingszeit: Zeit-/Höhendaten der Originalfahrt, Sessiongewichte und Rollwiderstand; windstill, angenommene Aerodynamik. Keine gemessene Leistung."><dt>Originalleistung (geschätzt)</dt><dd>{unavailable || session.original_power_w === null || session.original_power_w === undefined ? 'Unbekannt' : '≈ ' + Math.round(session.original_power_w).toLocaleString('de-DE') + ' W'}</dd></div>
      </dl>
      <div className="training-actions" aria-label="Training steuern">
        <button data-control="play" aria-label={session?.state === 'paused' ? 'Fortsetzen' : 'Training starten'} title={start.enabled ? (session?.state === 'paused' ? 'Fortsetzen' : 'Training starten') : `${start.title} ${start.instruction}`}
          disabled={!start.enabled}
          onClick={() => { void command(session?.state === 'paused' ? 'resume' : 'start') }}>
          <MediaIcon kind="play" />
        </button>
        <button data-control="pause" aria-label="Pause" title="Pause" disabled={busy || exiting || session?.state !== 'running'} onClick={() => { void command('pause') }}>
          <MediaIcon kind="pause" />
        </button>
        <button data-control="stop" aria-label="Training beenden" title="Training beenden" disabled={stopping || exiting || !session || !['ready', 'running', 'paused'].includes(session.state)}
          onClick={() => { setStopSessionId(session!.id); setWindow('stop') }}>
          <MediaIcon kind="stop" />
        </button>
        <button aria-label="Speichern" title={saving ? 'Speicherbestätigung wird abgewartet' : 'Speichern'} aria-busy={saving}
          disabled={saving || exiting || busy || dataStale || !session || ['disabled', 'not_started', 'error'].includes(session.recording_status)}
          onClick={() => { void save() }}>
          <svg viewBox="0 0 24 24" className="media-icon" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"><path d="M3 3H17L21 7V21H3Z M7 3V10H16V3 M7 21V14H17V21" /><path d="M13 5V8" /></svg>
        </button>
      </div>
      {hasAnalysis && <button onClick={() => setWindow('analysis')} disabled={exiting || dataStale}>Zusammenfassung</button>}
      {session && <GearControls session={session} stale={dataStale} />}
      <div className="training-caption"><span>{session?.trainer_type === 'ble_gear' ? '' : session?.trainer_type && session.trainer_type !== 'mock' ? trainerLabels[session.trainer_type] + (session.trainer_type === 'ble_test' ? ' · keine Widerstandssteuerung' : '') : !session && quickStart ? (search?.error ?? (search?.id ? (preferred ?? 'Trainer') + ' gefunden' : (preferred ?? 'Trainer') + ' wird gesucht …')) : 'Nur MockTrainer · keine reale Hardware'}</span><span role={savedNotice ? 'status' : undefined}>{savedNotice ?? (session ? messages[session.reason] ?? 'Automatische lokale Aufzeichnung' : quickStart ? 'Streckendatei über das Menü auswählen.' : 'Strecke über das Menü auswählen und vorbereiten.')}</span></div>
      <section className="dashboard-trainer" aria-label="Trainerstatus">
        {quickStart && !active && <section aria-label="Bluetooth-Trainersuche">
          <p role="status">{search?.error ?? (search?.id ? (search.devices.find(device => device.id === search.id)?.name ?? 'Trainer') + ' bereit.' : (preferred ?? 'Trainer') + ' wird gesucht …')}</p>
          {search && !search.id && <button disabled={busy} onClick={() => { retried.current = null; searchAgain() }}>Trainer erneut suchen</button>}
          {search && !search.id && search.devices.length > 0 && <label>Gefundene Bluetooth-Trainer
            <select value="" disabled={busy} onChange={event => {
              const id = event.target.value
              if (id) { recordTrainerInteraction('trainer_selected', scanMode); setSearch({ ...search, id, error: undefined }) }
            }}>
              <option value="">Trainer auswählen</option>
              {search.devices.map(device => <option key={device.id} value={device.id}>{device.name}</option>)}
            </select>
          </label>}
        </section>}
        {quickStart && <ClickControl autoConnect compact />}
      {!quickStart && <TrainerSelection value={trainerId} disabled={busy || !!active}
        onChange={setTrainerId} onBusy={setTrainerBusy} usedSelection={usedTrainerId}  />}
      {candidate && !chosen && <p role="alert">Kein fahrbarer Abschnitt mit vollständigen Höhen gefunden.</p>}
      {busy && <p role="status">Trainerverbindung und Fähigkeiten werden vorbereitet …</p>}
      {candidate && !active && <section className="training-prepare" aria-label="Training vorbereiten">
        {chosen && (candidate.resume
          ? <p>Fortsetzung der letzten Fahrt ab km {kilometres(candidate.resume.startOffsetM, 1).replace(' km', '')} · noch {kilometres(chosen.segment.distance_m - candidate.resume.startOffsetM, 1)}. Distanz, Zeit und Durchschnitte beginnen bei null.</p>
          : <p>Strecke: {kilometres(chosen.segment.distance_m)}{options.length > 1 ? ' · längster fahrbarer Abschnitt' : ''}</p>)}
        {quickStart && chosen && prepareFailed !== candidate && <p role="status">{busy ? 'Training wird vorbereitet …' : 'Wird automatisch vorbereitet, sobald der Trainer bereit ist.'}</p>}
        {(!quickStart || prepareFailed === candidate) && <button disabled={!canPrepare} onClick={prepareSelected}>{!quickStart && trainerId === null ? 'Mock-Training vorbereiten' : 'Training vorbereiten'}</button>}
      </section>}
      </section>
      <div className="load-corner"><TrainerLoadStatus session={session ?? null} /></div>

      </div>
  </>

  return <>
    <header className="app-header"><div className="app-brand"><h1>RouteRide</h1>
      <p className="app-version">Version {programVersion}</p></div>
      <nav aria-label="Hauptmenü">
        <button onClick={() => { recordTrainerInteraction('import_opened'); setWindow('import') }}
          disabled={exiting}>Strecke importieren</button>
        {resume?.point && <button onClick={() => { setWindow(null); resume.onContinue() }}
          disabled={exiting || busy || resume.busy || !!active || dataStale}
          title={`${resume.point.route_name} ab km ${kilometres(resume.point.position_m, 1).replace(' km', '')} weiterfahren`}>Letzte Fahrt fortsetzen</button>}
        <button onClick={() => setWindow('history')} disabled={exiting}>Trainingshistorie</button>
        <button onClick={() => setWindow('settings')} disabled={exiting}>Einstellungen</button>
        <button onClick={() => setWindow('exit')} disabled={busy || exiting || dataStale || session === undefined}>Beenden</button>
      </nav>
    </header>
    <section aria-labelledby="training-title" className="training-panel">
      <h2 id="training-title" className="sr-only">{session?.trainer_type && session.trainer_type !== 'mock' ? 'Streckentraining mit Bluetooth-Telemetrie' : 'Streckentraining mit MockTrainer'}</h2>
      <div className="training-heading"><strong>{session?.route_name ?? candidate?.name ?? candidate?.file?.name ?? 'Noch keine Strecke ausgewählt'}</strong>
        <span aria-live="polite">{dataStale ? 'Daten nicht aktuell' : session ? labels[session.state] : session === null ? 'Noch kein Training' : 'Wird geladen …'}</span></div>
      {dataStale && <p role="alert">Trainingszustand nicht erreichbar. Anzeigen sind veraltet. Das Training kann im Backend weiterlaufen; Pause oder Beenden versuchen.</p>}
      {!window && (c.error || failure) && <p role="alert">{c.error || failure}</p>}
      {!window && resume?.error && <p role="alert">{resume.error}</p>}
      {!window && preparationFailure && <div role="alert">
        <p>{preparationFailure}</p>
        <div className="actions">
          {candidate && <button disabled={busy || dataStale} onClick={() => {
            recordTrainerInteraction('retry_clicked', session?.trainer_type)
            retried.current = null
            searchAgain()
            document.getElementById('trainer-mode')?.focus()
          }}>Trainer erneut auswählen</button>}
          <button onClick={() => { recordTrainerInteraction('diagnostics_opened'); setWindow('diagnostics') }}>Trainerdiagnose und Bericht</button>
        </div>
      </div>}
      {session?.stop_confirmed === false && <div role="alert">
        <p>Stop wurde nicht bestätigt.</p>
        {physicalGears && <p>Tritt nicht weiter und prüfe den Trainer.</p>}
      </div>}
      {session?.recording_status === 'error' && <p role="alert">Trainingsaufzeichnung ist unvollständig. Bitte lokalen Speicher prüfen.</p>}
      <TrainingProfile session={session ?? null} stale={dataStale} aside={controls} fallback={candidate ?
        <div className="route-visuals"><RouteMap profile={candidate.profile} /><div className="elevation-view"><h4>Höhenprofil</h4><ElevationProfile profile={candidate.profile} compact /></div></div> :
        <div className="route-visuals empty-visuals"><div><h4>Streckenkarte</h4><p>GPX- oder FIT-Datei über das Menü einlesen.</p></div><div><h4>Höhenprofil</h4><p>Nach der Streckenauswahl verfügbar.</p></div></div>} />
    </section>
    {window === 'import' && <WindowDialog title="Strecke importieren"
      onClose={() => { recordTrainerInteraction('import_closed'); setWindow(null) }} busy={busy}>
      {busy && <p role="status">Die Fahrt wird vorbereitet. Bei Bluetooth wird zuerst der Fitnessgeräte-Dienst geprüft.</p>}
      {importContent}
      {!candidate && <p>Bitte eine Datei einlesen oder eine Bibliotheksstrecke auswählen.</p>}
      <button onClick={() => setWindow(null)} disabled={busy}>Zurück zum Training</button>
    </WindowDialog>}
    {window === 'history' && <WindowDialog title="Trainingshistorie" onClose={() => setWindow(null)}>
      <TrainingHistory revision={session ? `${session.id}:${session.state}` : ''} />
    </WindowDialog>}
    {window === 'diagnostics' && <WindowDialog title="Trainerdiagnose und Bericht" onClose={() => setWindow(null)}>
      <TrainerDiagnostics />
    </WindowDialog>}
    {window === 'analysis' && hasAnalysis && <WindowDialog title="Zusammenfassung" onClose={() => setWindow(null)}>
      <TrainingAnalysis key={session.id} sessionId={session.id} />
    </WindowDialog>}
    {window === 'settings' && <WindowDialog title="Einstellungen" onClose={() => setWindow(null)} busy={busy || exiting || maintenance}>
      <fieldset className="control-fieldset" disabled={maintenance}>
      <details><summary>Datensicherung und Wiederherstellung</summary><DataBackup sessionId={session?.id ?? null}
        disabled={busy || exiting || dataStale || session === undefined || !!active}
        onBusy={setMaintenance} onRestored={() => globalThis.window.location.reload()} /></details>
      <TrainingSettings />
      <section className="trainer-mode-settings" aria-label="Trainer">
        <h3>Trainer</h3>
        <label htmlFor="trainer-mode">Trainereinstellung</label>
        <select id="trainer-mode" value={active && session ? (session.trainer_type === 'mock' ? 'manual' : session.trainer_type) : quickStart ? scanMode : 'manual'}
          disabled={busy || trainerBusy || !!active || dataStale}
          onChange={event => {
            const mode = event.target.value
            setTrainerId(null)
            attempted.current = candidate
            retried.current = null
            setSearch(null)
            if (mode === 'manual') {
              setManual(true)
              recordTrainerInteraction('manual_selected')
            } else {
              setManual(false)
              setExplicitMode(true)
              setScanMode(mode as TrainerChoice['kind'])
              setSearchRevision(value => value + 1)
              recordTrainerInteraction('quick_selected', mode as TrainerChoice['kind'])
            }
          }}>
          <option value="ble_gear">Virtuelle Schaltung mit Trainerlast</option>
          <option value="ble">Nur Trainerwerte lesen</option>
          <option value="manual">Mock- und Testtrainer manuell wählen</option>
        </select>
        {!!active && session && <p>Aktive Fahrt · {trainerLabels[session.trainer_type]}. Zum Wechseln zuerst Training beenden.</p>}
        <p className="hint">Standard ist „Virtuelle Schaltung mit Trainerlast“. Die übrigen Modi dienen Entwicklung und Tests.</p>
        {quickStart && <ClickControl />}
      </section>
      <p><button onClick={() => { recordTrainerInteraction('diagnostics_opened'); setWindow('diagnostics') }}>Trainerdiagnose und Bericht</button></p>
      {c.error && <p role="alert">{c.error}</p>}
      </fieldset>
    </WindowDialog>}
    {(window === 'stop' || window === 'exit') && <WindowDialog title={window === 'exit' ? 'Anwendung beenden?' : 'Training beenden?'} onClose={() => setWindow(null)} busy={exiting || (window === 'exit' ? busy : stopping)}>
      <p>{window === 'exit' ? 'Die laufende Fahrt wird kontrolliert beendet und die Aufzeichnung gesichert. Dies betrifft alle verbundenen Browser.' : 'Die bisherige Fahrt bleibt lokal erhalten. Das Training wird beendet.'}</p>
      {failure && <p role="alert">{failure}</p>}
      {c.error && <p role="alert">{c.error}</p>}
      <div className="actions"><button disabled={exiting || (window === 'exit' ? busy : stopping)} onClick={() => setWindow(null)}>Abbrechen</button>
        <button disabled={exiting || (window === 'exit' ? busy : stopping || stopSessionId !== session?.id)} onClick={() => {
          if (window === 'exit') void quit()
          else void command('stop').then(s => { if (s && s.state === 'finished') setWindow(s.recording_status === 'disabled' ? null : 'analysis') })
        }}>{window === 'exit' ? 'Anwendung beenden' : 'Training endgültig beenden'}</button></div>
    </WindowDialog>}
  </>
}
