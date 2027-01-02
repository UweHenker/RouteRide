import { startPermission } from '../features/startPermission'
import { CONTROL_SETTLE_MS, primaryControl } from '../features/primaryControl'
import MediaIcon from './MediaIcon'
import TrainingAnalysis from './TrainingAnalysis'
import DataBackup from './DataBackup'
import TrainerDiagnostics from './TrainerDiagnostics'
import TrainerSelection from './TrainerSelection'
import TrainerConnection from './TrainerConnection'
import { matchingTrainers, searchFailure, storeAddress, storeConnection, storedAddress, storedConnection, WIFI_LINK_LOST_MESSAGE, wifiReconnect, type Connection } from '../features/trainerConnection'
import { controlsGearLoad, preferredTrainer, recordTrainerInteraction, scanTrainers, trainerLabels, type TrainerChoice } from '../api/trainers'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type useLiveSession from '../features/useLiveSession'
import useTrainingController, { type TrainingCandidate } from '../features/useTrainingController'
import useComparisonTrend, { trendAppearance } from '../features/useComparisonTrend'
import { trainerPreparationMessage } from '../features/trainerPreparation'
import { exitApplication, saveTraining } from '../api/application'
import { SIMULATION_SPEEDS, setSimulationSpeed, type SimulationSpeed } from '../api/sessions'
import { APPLICATION_EXITED_EVENT } from '../features/backendWatch'
import TrainingProfile from './TrainingProfile'
import { programVersion } from '../features/programVersion'
import useWakeLock from '../features/useWakeLock'
import useNow from '../features/useNow'
import { storeCurveZoom, storedCurveZoom } from '../features/curveZoom'
import useTheme from '../features/theme'
import { gapPositions, originalPaceKmh, phaseTones, progressPct, recordingChip, trainerChip, type StatusChip, preparationHint } from '../features/cockpit'
import InfoDialog from './InfoDialog'
import FreiRadLogo from './FreiRadLogo'
import RouteMap from './RouteMap'
import ElevationProfile from './ElevationProfile'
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
const format = (v: number, digits = 1) => v.toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits })
// Power, cadence and elevation as whole numbers in the cockpit tiles; speed and grade keep one decimal.
const WHOLE = 0
const kilometres = (m: number, digits = 3) => (m / 1000).toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + ' km'
const arrivalClock = (ms: number) => new Date(ms).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
// #204: gaps under 1 km in whole metres, from 1 km in kilometres with two decimals (#63).
const gapText = (delta: number) => (delta > 0 ? '+' : delta < 0 ? '−' : '') + (Math.abs(delta) < 1000
  ? Math.round(Math.abs(delta)).toLocaleString('de-DE') + ' m' : kilometres(Math.abs(delta), 2))
function Chip({ chip, live = false }: { chip: StatusChip; live?: boolean }) {
  return <li className={`status-chip tone-${chip.tone}`}><span className="chip-dot" aria-hidden="true" />
    <span className="chip-label">{chip.label}</span> <span className="chip-value" aria-live={live ? 'polite' : undefined}>{chip.value}</span></li>
}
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
  // #256: the stored connection decides what is searched; WLAN needs neither Bluetooth nor a trainer name.
  const [connection, setConnection] = useState<Connection>(storedConnection)
  const [address, setAddress] = useState(storedAddress)
  const [connectionKept, setConnectionKept] = useState(true)
  const [scanMode, setScanMode] = useState<TrainerChoice['kind']>(() => storedConnection() === 'wifi' ? 'wifi_gear' : 'ble_gear')
  const [explicitMode, setExplicitMode] = useState(() => storedConnection() === 'wifi')
  const [search, setSearch] = useState<{
    id: string | null; foundAt: number; devices: TrainerChoice[]; error?: string
  } | null>(null)
  const [searchRevision, setSearchRevision] = useState(0)
  const attempted = useRef<TrainingCandidate | null>(null)
  // The prepare button only appears in the quick start after an automatic preparation failed.
  const [prepareFailed, setPrepareFailed] = useState<TrainingCandidate | null>(null)
  const retried = useRef<TrainingCandidate | null>(null)
  // #256: the faulted WLAN ride for which the rider asked to reconnect.
  const [reconnecting, setReconnecting] = useState<string | null>(null)
  const quickStart = (preferred !== null || explicitMode) && !manual
  const c = useTrainingController(candidate, feed, (quickStart ? search?.id : trainerId) ?? null)
  const { session, busy, stopping, dataStale, fresh, options, chosen, active, command } = c
  const trend = useComparisonTrend(session, dataStale)
  const now = useNow()
  const trendStyle = trendAppearance[trend]
  const { theme, choose: chooseTheme, persisted: themePersisted } = useTheme()
  // #203: map focus enlarges the map; comparison, controls and status stay visible.
  const [mapFocus, setMapFocus] = useState(false)
  // #259: map setting, kept in this browser.
  const [curveZoom, setCurveZoom] = useState(storedCurveZoom)
  const [curveZoomKept, setCurveZoomKept] = useState(true)
  // #216, ADR 0052: with the box ticked, Start rides the loaded route as a simulation without trainer.
  const [simulate, setSimulate] = useState(false)
  const [simulationSpeed, setSpeed] = useState<SimulationSpeed>(5)
  const [pendingStart, setPendingStart] = useState<string | null>(null)
  const [speedError, setSpeedError] = useState<string | null>(null)
  const [settling, setSettling] = useState(false)
  const settleTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useEffect(() => () => clearTimeout(settleTimer.current), [])
  // #261: from the start to the end of the ride, pauses included; the backend asks the operating system.
  const wakeLock = useWakeLock(session?.state === 'running' || session?.state === 'paused')
  const simulationActive = !!active && !!session?.simulation_speed
  const realActive = !!active && !session?.simulation_speed
  // After preparing, the simulation starts at once with the first sample of the virtual rider.
  useEffect(() => {
    if (!pendingStart) return
    const prepared = session?.id === pendingStart ? session : null
    const ready = prepared?.state === 'ready' && startPermission({ session: prepared, busy, exiting: false, dataStale, fresh: !!fresh }).enabled
    if (prepared && prepared.state !== 'ready') { const clear = setTimeout(() => setPendingStart(null), 0); return () => clearTimeout(clear) }
    if (!ready) return
    const go = setTimeout(() => { setPendingStart(null); void command('start') }, 0)
    return () => clearTimeout(go)
  }, [pendingStart, session, busy, dataStale, fresh, command])
  const [window, setWindow] = useState<'import' | 'history' | 'settings' | 'analysis' |
    'info' | 'diagnostics' | 'stop' | 'exit' | null>(null)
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

  const canSearch = quickStart && !simulate && !active && session !== undefined && !dataStale
  // Issue: open the route import right after start, while the trainer is searched.
  const importOpened = useRef(false)
  const faulted = session?.state === 'fault'
  useEffect(() => {
    // After a fault the warning and its next steps come first; the dialog would cover them (#256).
    if (!quickStart || session === undefined || active || faulted || candidate || importOpened.current) return
    const open = setTimeout(() => {
      importOpened.current = true
      recordTrainerInteraction('import_opened'); setWindow(current => current ?? 'import')
    }, 0)
    return () => clearTimeout(open)
  }, [quickStart, session, active, faulted, candidate])
  useEffect(() => {
    if (!canSearch) return
    const controller = new AbortController()
    void scanTrainers(scanMode, controller.signal, scanMode === 'wifi_gear' ? address : undefined).then(devices => {
      if (controller.signal.aborted) return
      const matches = matchingTrainers(devices, preferred, scanMode)
      setSearch({
        id: matches.length === 1 ? matches[0].id : null,
        foundAt: performance.now(), devices,
        error: matches.length === 1 ? undefined : searchFailure(matches.length, preferred ?? 'Trainer', scanMode),
      })
    }).catch(error => {
      if (controller.signal.aborted) return
      setSearch({ id: null, foundAt: 0, devices: [],
        error: error instanceof Error ? error.message : 'Trainersuche fehlgeschlagen.' })
    })
    return () => controller.abort()
  }, [canSearch, preferred, scanMode, searchRevision, address])

  /** Explicit choice in the settings: search at once, prepare a loaded route only on request. */
  function searchWith(mode: TrainerChoice['kind']) {
    setTrainerId(null)
    attempted.current = candidate
    setPrepareFailed(candidate) // Shows the prepare button for a route that is already loaded.
    retried.current = null
    setSearch(null)
    setManual(false)
    setExplicitMode(true)
    setScanMode(mode)
    setSearchRevision(value => value + 1)
    recordTrainerInteraction('quick_selected', mode)
  }

  function searchAgain() {
    attempted.current = null
    setSearch(null)
    setSearchRevision(value => value + 1)
  }

  /** #256: after a WLAN loss, search the trainer again (also under a new address) and prepare the rest
   * of the same ride. Preparing sends no load; the ride starts as always by pedalling or Start. */
  function reconnect() {
    if (!resume?.point || resume.busy) return
    recordTrainerInteraction('reconnect_clicked', 'wifi_gear')
    setReconnecting(session?.id ?? null)
    retried.current = null
    setPrepareFailed(null)
    setManual(false)
    setExplicitMode(true)
    setScanMode('wifi_gear')
    searchAgain()
    setWindow(null)
    resume.onContinue()
  }

  useEffect(() => {
    if (simulate || !canSearch || busy || !candidate || !chosen?.trainable || !search?.id ||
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
      } else if (retried.current !== candidate && (!state || state.reason === 'connection_failed' || state.reason.startsWith('ftms_link_') || state.reason.startsWith('dircon_') || state.reason === 'ftms_feature_read_failed')) {
        retried.current = candidate
        searchAgain()
      } else {
        setPrepareFailed(candidate)
      }
    })
  }, [busy, candidate, canSearch, chosen?.trainable, command, search, window, simulate])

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
  if (ended !== null) return <section className="ended-screen"><h1>FreiRad</h1><h2>Anwendung beendet</h2>
    <p>Die laufende Fahrt wurde kontrolliert beendet und die Aufzeichnung gesichert. Du kannst dieses Browserfenster schließen.</p>
    {!ended && <p>Der separat gestartete Entwicklungsserver läuft noch. Beende ihn im Terminal mit Ctrl+C.</p>}</section>
  const hasAnalysis = session && ['finished', 'fault', 'disconnected'].includes(session.state)
    && !['disabled', 'not_started'].includes(session.recording_status)
  const physicalGears = controlsGearLoad(session?.trainer_type)
  const wireless = scanMode === 'wifi_gear' ? 'WLAN' : 'Bluetooth'
  const preparationFailure = session?.state === 'fault' ? trainerPreparationMessage(session.reason, session.trainer_type) : undefined
  const wifiLost = wifiReconnect(session, resume?.point)
  const unavailable = dataStale || !session
  const metric = (v: number | null | undefined, unit: string, sensor = false, digits = 1) =>
    unavailable || (sensor && !fresh) || v === null || v === undefined ? 'Unbekannt'
      : <><span className="metric-number">{format(v, digits)}</span> <span className="metric-unit">{unit}</span></>
  // #175/#188: the average stands below the current value in the same cell; it stays readable while values are missing.
  const average = (v: number | null | undefined, unit: string, label: string, digits = 1) => unavailable || v === null || v === undefined ? null
    : <span className="metric-average" title={label}> <abbr title={label} aria-label="Durchschnitt">Ø</abbr> {format(v, digits)} {unit}</span>
  // #189: wall-clock arrival from the expected remaining riding time.
  const arrival = unavailable ? 'Unbekannt' : session.remaining_m <= 0 ? 'Ziel erreicht'
    : session.expected_remaining_s === null || session.expected_remaining_s === undefined ? 'Unbekannt'
      : <><span className="metric-number">{arrivalClock(now + session.expected_remaining_s * 1000 / (session.simulation_speed ?? 1))}</span> <span className="metric-unit">Uhr</span></>
  const original = !dataStale && session?.original.status === 'available' ? session.original.distance_m : null
  const delta = original !== null && original !== undefined && session ? session.distance_m - original : null
  const distance = (v: number | null | undefined) => unavailable || v === null || v === undefined ? 'Unbekannt'
    : <><span className="metric-number">{kilometres(v, 1).replace(' km', '')}</span> <span className="metric-unit">km</span></>
  // #216: in a simulation the "measured" values come from the virtual rider.
  const measured = session?.simulation_speed ? 'simuliert' : 'gemessen'
  const progress = progressPct(session, dataStale)
  const pace = originalPaceKmh(session, dataStale)
  const positions = delta === null ? null : gapPositions(delta)
  const comparing = !unavailable && session.original.status === 'available'
  // The header has room for the first sentence; the trainer card shows the whole advice.
  const searching = quickStart && !active ? (search?.error?.split(/(?<=\.) /)[0] ?? (search?.id ? (search.devices.find(device => device.id === search.id)?.name ?? 'Trainer') + ' gefunden' : (preferred ?? 'Trainer') + ' wird gesucht …')) : null
  const trainer = trainerChip(session, dataStale, searching)
  const phase: StatusChip = { label: 'Fahrt', value: dataStale ? 'Daten nicht aktuell' : session ? labels[session.state] : session === null ? 'Noch kein Training' : 'Wird geladen …',
    tone: dataStale ? 'warn' : session ? phaseTones[session.state] : 'neutral' }
  const savedNotice = notice && session && notice.id === session.id ? notice.text : null
  const start = startPermission({ session, busy, exiting, dataStale, fresh: !!fresh })
  // #216: the box replaces the trainer ride only while no real ride is prepared or running.
  const simulationStart = simulate && !active
  const canSimulate = simulationStart && !busy && !exiting && !dataStale && session !== undefined
    && !!candidate && !!chosen?.trainable && pendingStart === null
  async function startSimulation() {
    if (!canSimulate) return
    const state = await command(undefined, simulationSpeed)
    if (state?.state === 'ready') setPendingStart(state.id)
  }
  async function changeSpeed(speed: SimulationSpeed) {
    setSpeed(speed); setSpeedError(null)
    if (!simulationActive || !session) return
    try { feed.publish(await setSimulationSpeed(session.id, speed, AbortSignal.timeout(10000))) }
    catch (e) { setSpeedError(e instanceof Error ? e.message : 'Geschwindigkeit nicht geändert.') }
  }
  // #258: action, label and permission of the single control follow from the actual ride state.
  const primary = primaryControl({ session, start, simulationStart, canSimulate, hasRoute: !!candidate, busy, exiting })
  function runPrimary() {
    if (!primary.enabled || settling) return
    const run = primary.action === 'simulate' ? startSimulation() : command(primary.action)
    // The button changes its meaning as soon as the ride state changes: the second click of a double
    // click must not pause a ride that has just started. The lock is aria-disabled, which keeps the
    // keyboard focus on the button.
    setSettling(true)
    void run.finally(() => {
      clearTimeout(settleTimer.current)
      settleTimer.current = setTimeout(() => setSettling(false), CONTROL_SETTLE_MS)
    })
  }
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
      <section className={`cockpit-card cockpit-comparison comparison-${comparing && delta !== null ? (delta > 0 ? 'ahead' : delta < 0 ? 'behind' : 'level') : 'none'}`} aria-labelledby="comparison-title">
        <div className="card-heading"><h3 id="comparison-title" className="card-title eyebrow-title">◆ Vergleich mit Originalfahrt</h3>
          {delta !== null && <span className={`trend-text trend-${trend}`}>{trendStyle.label}</span>}</div>
        <dl className="training-metrics main-metrics comparison-metrics">
          <div className="metric-gap"><dt data-source="berechnet">Abstand zur Originalfahrt</dt><dd>{delta === null ? 'Unbekannt' : <span className="gap-value">{gapText(delta)}</span>}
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
          <div><dt data-source="berechnet">Gefahrene Distanz der Originalfahrt</dt><dd>{distance(original)}</dd></div>
          <div><dt data-source="berechnet">Ø Tempo der Originalfahrt</dt><dd>{pace === null ? 'Unbekannt' : <><span className="metric-number">{format(pace)}</span> <span className="metric-unit">km/h</span></>}</dd></div>
          <div title="Modellschätzung bei gleicher aktiver Trainingszeit: Zeit-/Höhendaten der Originalfahrt, Sessiongewichte und Rollwiderstand; windstill, angenommene Aerodynamik. Keine gemessene Leistung."><dt data-source="geschätzt">Originalleistung (geschätzt)</dt><dd>{unavailable || session.original_power_w === null || session.original_power_w === undefined ? 'Unbekannt' : '≈ ' + Math.round(session.original_power_w).toLocaleString('de-DE') + ' W'}</dd></div>
        </dl>
        {positions ? <div className="gap-line" role="img" aria-label={`Schematische Lage: ${delta! > 0 ? 'du liegst vor der Originalfahrt' : delta! < 0 ? 'du liegst hinter der Originalfahrt' : 'gleichauf mit der Originalfahrt'}`}>
          <span className="gap-track" />
          {/* The stretch between the two markers: green when ahead, red when behind, like the gap value. */}
          {delta !== 0 && <span className={`gap-span ${delta! > 0 ? 'gap-span-ahead' : 'gap-span-behind'}`} aria-hidden="true"
            style={{ left: Math.min(positions.original_pct, positions.training_pct) + '%', width: Math.abs(positions.training_pct - positions.original_pct) + '%' }} />}
          <span className="gap-marker gap-original" style={{ left: positions.original_pct + '%' }}><span className="gap-shape" /><span className="gap-name">Original</span></span>
          <span className="gap-marker gap-training" style={{ left: positions.training_pct + '%' }}><span className="gap-shape" /><span className="gap-name">Du</span></span>
        </div> : <p className="comparison-missing">{unavailable ? 'Vergleich erst mit aktuellen Daten.' : session.original.status === 'available'
          ? 'Vergleich startet mit der Fahrt.' : 'Kein Gegner: Die Originalfahrt hat keine gültigen Zeitangaben.'}</p>}
      </section>
      <section className="cockpit-live" aria-label="Live-Werte">
      <dl className="training-metrics main-metrics live-metrics">
        <div className="metric-tile"><dt data-source="berechnet">Geschwindigkeit</dt><dd><span className="metric-strong">{metric(session ? session.speed_mps * 3.6 : null, 'km/h')}</span>
          {average(session?.average_speed_mps === null || session?.average_speed_mps === undefined ? null : session.average_speed_mps * 3.6, 'km/h', 'Durchschnittsgeschwindigkeit seit Trainingsbeginn')}</dd></div>
        <div className="metric-tile"><dt data-source={measured}>Leistung</dt><dd><span className="metric-strong">{metric(session?.power_w, 'W', true, WHOLE)}</span>
          {average(session?.average_power_w, 'W', 'Durchschnittsleistung seit Trainingsbeginn', WHOLE)}</dd></div>
        <div className="metric-tile"><dt data-source={measured}>Trittfrequenz</dt><dd>{metric(session?.cadence_rpm, 'U/min', true, WHOLE)}</dd></div>
        <div className="metric-tile"><dt data-source="Strecke">Steigung</dt><dd>{metric(session?.grade_pct, '%')}</dd></div>
        <div className="metric-tile"><dt data-source="Strecke">Höhe</dt><dd>{metric(session?.elevation_m, 'm', false, WHOLE)}</dd></div>
        <div className="metric-tile"><dt data-source={measured}>Herzfrequenz</dt><dd>{metric(session?.heart_rate_bpm, 'bpm', true)}</dd></div>
      </dl>
      </section>
      {session && <GearControls session={session} stale={dataStale} />}
      <section className="dashboard-trainer" aria-label="Trainerstatus">
        {quickStart && !active && <section aria-label={`${wireless}-Trainersuche`}>
          <p role="status">{search?.error ?? (search?.id ? (search.devices.find(device => device.id === search.id)?.name ?? 'Trainer') + ' bereit.' : (preferred ?? 'Trainer') + ' wird gesucht …')}</p>
          {search && !search.id && <button disabled={busy} onClick={() => { retried.current = null; searchAgain() }}>Trainer erneut suchen</button>}
          {search && !search.id && search.devices.length > 0 && <label>Gefundene {wireless}-Trainer
            <select value="" disabled={busy} onChange={event => {
              const id = event.target.value
              if (id) { recordTrainerInteraction('trainer_selected', scanMode); setSearch({ ...search, id, error: undefined }) }
            }}>
              <option value="">Trainer auswählen</option>
              {search.devices.map(device => <option key={device.id} value={device.id}>{device.name}</option>)}
            </select>
          </label>}
        </section>}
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

      </div>
  </>

  return <>
    <header className="app-header cockpit-header">
      <div className="app-brand"><FreiRadLogo />
        <div><h1>FreiRad</h1><p className="app-tagline">Performance Cockpit</p><p className="app-version">Version {programVersion}</p></div></div>
      <nav aria-label="Hauptmenü">
        <button onClick={() => { recordTrainerInteraction('import_opened'); setWindow('import') }}
          disabled={exiting}>Strecke importieren</button>
        {resume?.point && <button onClick={() => { setWindow(null); resume.onContinue() }}
          disabled={exiting || busy || resume.busy || !!active || dataStale}
          title={`${resume.point.route_name} ab km ${kilometres(resume.point.position_m, 1).replace(' km', '')} weiterfahren`}>Letzte Fahrt fortsetzen</button>}
        <button onClick={() => setWindow('history')} disabled={exiting}>Trainingshistorie</button>
        <button onClick={() => setWindow('settings')} disabled={exiting}>Einstellungen</button>
        <button onClick={() => setWindow('info')} disabled={exiting}>Info</button>
        <button onClick={() => setWindow('exit')} disabled={busy || exiting || dataStale || session === undefined}>Beenden</button>
      </nav>
      <div className="header-tools">
        <ul className="status-chips trainer-pill" aria-label="Trainerverbindung"><Chip chip={trainer} /></ul>
        <button type="button" className="icon-button" aria-pressed={mapFocus} title={mapFocus ? 'Kartenfokus verlassen' : 'Kartenfokus'}
          onClick={() => setMapFocus(value => !value)}><svg viewBox="0 0 24 24" aria-hidden="true" className="tool-icon"><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M14 4V20" /></svg>
          <span className="sr-only">Kartenfokus</span></button>
        <button type="button" className="icon-button" aria-pressed={theme === 'dark'}
          title={theme === 'dark' ? 'Helles Design wählen' : 'Dunkles Design wählen'}
          onClick={() => chooseTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? <svg viewBox="0 0 24 24" aria-hidden="true" className="tool-icon"><circle cx="12" cy="12" r="4" /><path d="M12 2V5M12 19V22M2 12H5M19 12H22M4.9 4.9 7 7M17 17 19.1 19.1M4.9 19.1 7 17M17 7 19.1 4.9" /></svg>
            : <svg viewBox="0 0 24 24" aria-hidden="true" className="tool-icon"><path d="M20 14.5A8 8 0 1 1 9.5 4 6.5 6.5 0 0 0 20 14.5Z" /></svg>}
          <span className="sr-only">Dunkles Design</span></button>
      </div>
      {!themePersisted && <p role="status" className="hint">Design gilt nur bis zum Neustart: Die Auswahl konnte nicht gespeichert werden.</p>}
    </header>
    <section aria-labelledby="training-title" className="training-panel" data-view={mapFocus ? 'map' : 'cockpit'}>
      <h2 id="training-title" className="sr-only">{session?.trainer_type && session.trainer_type !== 'mock' ? session.trainer_type === 'wifi_gear' ? 'Streckentraining mit WLAN-Trainer' : 'Streckentraining mit Bluetooth-Telemetrie' : 'Streckentraining mit MockTrainer'}</h2>
      <section className="cockpit-card cockpit-route" aria-label="Strecke und Fortschritt">
        <div className="route-title"><strong className="route-name">{session?.route_name ?? candidate?.name ?? candidate?.file?.name ?? 'Noch keine Strecke ausgewählt'}</strong>
          <span className="route-total">{session && !dataStale ? 'Gesamt ' + kilometres(session.length_m, 1) : candidate && chosen ? 'Gesamt ' + kilometres(chosen.segment.distance_m, 1) : 'GPX oder FIT über „Strecke importieren“'}</span></div>
        <dl className="training-metrics main-metrics progress-metrics">
          <div><dt>Gefahrene Distanz</dt><dd>{distance(session?.distance_m)}</dd></div>
          <div><dt>Restdistanz</dt><dd>{distance(session?.remaining_m)}</dd></div>
          <div><dt>Trainingszeit</dt><dd>{unavailable ? 'Unbekannt' : <span className="metric-number">{duration(session.elapsed_s)}</span>}</dd></div>
          <div className="metric-arrival" title="Uhrzeit der Ankunft im Ziel, an das eigene Tempo angepasst; mit Zeitstempeln der Originalfahrt geht der Rest der Strecke ein, ihre Stopps nicht. Pausen verschieben die Ankunft."><dt>Erwartete Ankunft</dt><dd>{arrival}</dd></div>
        </dl>
      </section>
      <div className="route-progress"><div className="progress-track" role="progressbar" aria-label="Streckenfortschritt" aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={progress === null ? undefined : Math.round(progress)} aria-valuetext={progress === null ? 'Unbekannt' : `${format(progress)} %`}>
        <span className="progress-fill" style={{ width: (progress ?? 0) + '%' }} /></div>
        <span className="progress-text">{progress === null ? '—' : format(progress) + ' %'}</span></div>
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
      {!window && wifiLost.lost && <div role="alert">
        <p>{WIFI_LINK_LOST_MESSAGE}</p>
        <p>{wifiLost.resumable ? 'FreiRad sucht den Trainer auf deinen Wunsch neu, auch unter einer neuen IP-Adresse, und bereitet die Fahrt ab der Abbruchstelle vor. Weiter geht es erst, wenn du antrittst oder Start drückst.'
          : 'Bitte den Trainer neu suchen und eine neue Fahrt vorbereiten.'}</p>
        <div className="actions">
          {wifiLost.resumable && (reconnecting === session?.id
            ? <p role="status">{busy ? 'Training wird vorbereitet …' : search?.error ?? 'Trainer wird neu gesucht …'}</p>
            : <button disabled={busy || dataStale || !!resume?.busy} onClick={reconnect}>Neu verbinden und weiterfahren</button>)}
          <button onClick={() => { recordTrainerInteraction('diagnostics_opened'); setWindow('diagnostics') }}>Trainerdiagnose und Bericht</button>
        </div>
      </div>}
      {session?.stop_confirmed === false && <div role="alert">
        <p>Stop wurde nicht bestätigt.</p>
        {physicalGears && <p>Tritt nicht weiter und prüfe den Trainer.</p>}
      </div>}
      {!dataStale && (session?.keep_awake === 'failed' || session?.keep_awake === 'unsupported') && wakeLock === 'unavailable'
        && <p role="status" className="hint keep-awake-hint">Bildschirm kann während der Fahrt ausgehen: Weder das Betriebssystem noch der Browser halten ihn wach. Bitte Bildschirmschoner und Energiesparen für die Fahrt selbst ausschalten.</p>}
      {session?.recording_status === 'error' && <p role="alert">Trainingsaufzeichnung ist unvollständig. Bitte lokalen Speicher prüfen.</p>}
      <TrainingProfile session={session ?? null} stale={dataStale} curveZoom={curveZoom} aside={controls} fallback={candidate ?
        <div className="route-visuals"><RouteMap profile={candidate.profile} /><div className="elevation-view"><h4>Höhenprofil</h4><ElevationProfile profile={candidate.profile} compact /></div></div> :
        <div className="route-visuals empty-visuals"><div><h4>Streckenkarte</h4><p>GPX- oder FIT-Datei über das Menü einlesen.</p></div><div><h4>Höhenprofil</h4><p>Nach der Streckenauswahl verfügbar.</p></div></div>} />
      <div className="cockpit-controls">
      <div className="training-actions" role="group" aria-label="Training steuern">
        {/* #258: one button for start, pause and resume; everything it shows comes from the session state. */}
        <button data-control="primary" data-action={primary.action} className="control-primary" aria-label={primary.name}
          title={primary.title} disabled={!primary.enabled && !settling} aria-disabled={!primary.enabled || settling} onClick={runPrimary}>
          <MediaIcon kind={primary.action === 'pause' ? 'pause' : 'play'} /><span className="control-label">{primary.label}</span>
        </button>
        <button data-control="stop" aria-label="Training beenden" title="Training beenden" disabled={stopping || exiting || !session || !['ready', 'running', 'paused'].includes(session.state)}
          onClick={() => { setStopSessionId(session!.id); setWindow('stop') }}>
          <MediaIcon kind="stop" /><span className="control-label">Beenden</span>
        </button>
        <button data-control="save" aria-label="Speichern" title={saving ? 'Speicherbestätigung wird abgewartet' : 'Speichern'} aria-busy={saving}
          disabled={saving || exiting || busy || dataStale || !session || ['disabled', 'not_started', 'error'].includes(session.recording_status)}
          onClick={() => { void save() }}>
          <svg viewBox="0 0 24 24" className="media-icon" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"><path d="M3 3H17L21 7V21H3Z M7 3V10H16V3 M7 21V14H17V21" /><path d="M13 5V8" /></svg>
          <span className="control-label">Speichern</span>
        </button>
      </div>
      <div className="simulation-controls" role="group" aria-label="Simulation">
        <label className="simulation-toggle" title={realActive ? 'Für eine Simulation zuerst die vorbereitete Fahrt beenden.' : 'Start fährt die geladene Strecke ohne Trainer ab; nichts wird gespeichert.'}>
          <input type="checkbox" checked={simulate || simulationActive} disabled={realActive || simulationActive || busy || exiting}
            onChange={event => { setSimulate(event.target.checked); setPendingStart(null) }} /> Simulation ohne Trainer</label>
        {(simulate || simulationActive) && <select aria-label="Zeitraffer" value={session?.simulation_speed && simulationActive ? session.simulation_speed : simulationSpeed}
          disabled={busy || exiting || dataStale} onChange={event => { void changeSpeed(Number(event.target.value) as SimulationSpeed) }}>
          {SIMULATION_SPEEDS.map(speed => <option key={speed} value={speed}>{speed}×</option>)}
        </select>}
        {speedError && <span role="alert" className="error">{speedError}</span>}
      </div>
      {hasAnalysis && <button className="summary-button" onClick={() => setWindow('analysis')} disabled={exiting || dataStale}>Zusammenfassung</button>}
      <ul className="status-chips session-chips" aria-label="Sitzungsstatus">
        <Chip chip={phase} live />
        <Chip chip={recordingChip(session, dataStale)} />
      </ul>
        <div className="training-caption"><span>{physicalGears ? '' : session?.trainer_type && session.trainer_type !== 'mock' ? trainerLabels[session.trainer_type] + (session.trainer_type === 'ble_test' ? ' · keine Widerstandssteuerung' : '') : !session && quickStart && !simulate ? (search?.error ?? (search?.id ? (preferred ?? 'Trainer') + ' gefunden' : (preferred ?? 'Trainer') + ' wird gesucht …')) : session?.simulation_speed ? `Simulation ohne Trainer · ${session.simulation_speed}× · keine Aufzeichnung` : 'Nur MockTrainer · keine reale Hardware'}</span><span role={savedNotice ? 'status' : undefined}>{savedNotice ?? (session ? (wifiLost.lost ? 'WLAN-Verbindung zum Trainer unterbrochen.' : messages[session.reason]) ?? (session.recording_status === 'disabled' ? 'Keine Aufzeichnung' : 'Automatische lokale Aufzeichnung') : preparationHint({ hasRoute: !!candidate, simulate, quickStart, automatic: prepareFailed !== candidate, trainerReady: !!search?.id }))}</span></div>
      </div>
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
    {window === 'info' && <InfoDialog onClose={() => setWindow(null)} />}
    {window === 'settings' && <WindowDialog title="Einstellungen" onClose={() => setWindow(null)} busy={busy || exiting || maintenance}>
      <fieldset className="control-fieldset" disabled={maintenance}>
      <details><summary>Datensicherung und Wiederherstellung</summary><DataBackup sessionId={session?.id ?? null}
        disabled={busy || exiting || dataStale || session === undefined || !!active}
        onBusy={setMaintenance} onRestored={() => globalThis.window.location.reload()} /></details>
      <TrainingSettings />
      <section className="map-settings" aria-label="Karte">
        <h3>Karte</h3>
        <label className="settings-toggle"><input type="checkbox" checked={curveZoom}
          onChange={event => { setCurveZoom(event.target.checked); setCurveZoomKept(storeCurveZoom(event.target.checked)) }} />
          Vor engen Kurven automatisch heranzoomen</label>
        <p className="hint">Etwa 100 m vor einer engen Kurve eine Stufe, kurz davor eine zweite; danach wie zuvor. Selbst zoomen hat in der Kurve Vorrang.</p>
        {!curveZoomKept && <p role="status" className="hint">Gilt nur bis zum Neustart: Die Auswahl konnte nicht gespeichert werden.</p>}
      </section>
      <section className="trainer-mode-settings" aria-label="Trainer">
        <h3>Trainer</h3>
        <TrainerConnection connection={connection} address={address} persisted={connectionKept}
          disabled={busy || trainerBusy || !!active || dataStale}
          onConnection={next => {
            setConnection(next); setConnectionKept(storeConnection(next))
            searchWith(next === 'wifi' ? 'wifi_gear' : 'ble_gear')
          }}
          onAddress={next => {
            setAddress(next); setConnectionKept(storeAddress(next))
            searchWith('wifi_gear')
          }} />
        <label htmlFor="trainer-mode">Trainereinstellung</label>
        <select id="trainer-mode" value={active && session ? (session.trainer_type === 'mock' ? 'manual' : physicalGears ? 'ble_gear' : session.trainer_type) : !quickStart ? 'manual' : scanMode === 'wifi_gear' ? 'ble_gear' : scanMode}
          disabled={busy || trainerBusy || !!active || dataStale}
          onChange={event => {
            const mode = event.target.value === 'ble_gear' && connection === 'wifi' ? 'wifi_gear' : event.target.value
            if (mode === 'manual') {
              setTrainerId(null)
              attempted.current = candidate
              retried.current = null
              setSearch(null)
              setManual(true)
              recordTrainerInteraction('manual_selected')
            } else searchWith(mode as TrainerChoice['kind'])
          }}>
          <option value="ble_gear">Virtuelle Schaltung mit Trainerlast</option>
          <option value="ble" disabled={connection === 'wifi'}>Nur Trainerwerte lesen{connection === 'wifi' ? ' (nur über Bluetooth)' : ''}</option>
          <option value="manual">Mock- und Testtrainer manuell wählen</option>
        </select>
        {!!active && session && <p>Aktive Fahrt · {trainerLabels[session.trainer_type]}. Zum Wechseln zuerst Training beenden.</p>}
        <p className="hint">Standard ist „Virtuelle Schaltung mit Trainerlast“. Die übrigen Modi dienen Entwicklung und Tests.</p>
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
