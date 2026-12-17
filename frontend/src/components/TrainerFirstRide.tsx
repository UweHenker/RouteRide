import { useEffect, useRef, useState } from 'react'
import FixedPowerTestPanel from './FixedPowerTestPanel'
import { trainerTest, type TrainerTest } from '../api/commissioning'

const reasons: Record<string, string> = {
  not_started: 'Noch kein Leistungstest gestartet.', testing: 'Begrenzter Leistungstest läuft.',
  user_stopped: 'Du hast den Test beendet.', time_limit: 'Das Zeitlimit wurde erreicht.',
  telemetry_unsafe: 'Messwerte fehlen, sind veraltet oder außerhalb der Testgrenzen.',
  command_failed: 'Der Trainer hat einen Testbefehl nicht bestätigt.',
  telemetry_lost: 'Die Verbindung oder der Datenempfang ist unterbrochen.',
  cancelled: 'Die Anfrage wurde abgebrochen.', shutdown: 'Die Anwendung wurde beendet.',
  disconnect_failed: 'Trennen wurde nicht bestätigt. Trainerverbindung prüfen.',
}
export default function TrainerFirstRide({ sessionId, canControl, onImport, onBusy }: {
  sessionId: string | null; canControl: boolean; onImport: () => void; onBusy: (busy: boolean) => void
}) {
  const [report, setReport] = useState<TrainerTest | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [sending, setSending] = useState<'start' | 'stop' | 'start_power_steps' | null>(null)
  const controller = useRef<AbortController | null>(null)
  const pending = useRef<'start' | 'stop' | 'start_power_steps' | null>(null), generation = useRef(0)
  useEffect(() => {
    const abort = new AbortController(); controller.current = abort
    let timer: ReturnType<typeof setTimeout> | undefined
    async function read() {
      const version = generation.current
      if (sessionId && pending.current !== 'stop') {
        try {
          const data = await trainerTest(sessionId, abort.signal)
          if (!abort.signal.aborted && version === generation.current) {
            setReport(data); setError(null)
          }
        } catch (e) {
          if (!abort.signal.aborted && version === generation.current && !pending.current) {
            setReport(null); setError(e instanceof Error ? e.message : 'Status nicht verfügbar.')
          }
        }
      }
      if (!abort.signal.aborted) timer = setTimeout(() => { void read() }, 1000)
    }
    void read()
    return () => { abort.abort(); clearTimeout(timer); controller.current = null; onBusy(false) }
  }, [sessionId, onBusy])
  useEffect(() => { onBusy(sending !== null || report?.status === 'running') }, [sending, report?.status, onBusy])
  async function command(action: 'start' | 'stop' | 'start_power_steps') {
    const abort = controller.current
    if (!sessionId || !abort || !canControl || !report
      || action !== 'stop' && (pending.current || !confirmed || !(action === 'start_power_steps' ? report.can_start_power_steps : report.can_start))
      || action === 'stop' && (pending.current === 'stop' || report.status !== 'running' || !report.test_id)) return
    const version = ++generation.current
    pending.current = action
    setSending(action); setError(null); setConfirmed(false)
    try {
      const data = await trainerTest(sessionId, abort.signal, { action, test_id: report.test_id })
      if (!abort.signal.aborted && version === generation.current) setReport(data)
    } catch (e) {
      if (!abort.signal.aborted && version === generation.current) {
        setReport(null); setError(e instanceof Error ? e.message : 'Testbefehl fehlgeschlagen.')
      }
    } finally {
      if (version === generation.current) {
        pending.current = null
        generation.current++  // Discard any status read that raced the response.
        if (!abort.signal.aborted) setSending(null)
      }
    }
  }
  const metric = (v: number | null, unit: string) => v === null ? 'Unbekannt'
    : v.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' ' + unit
  const source = report?.source === 'ble_test' ? 'Simulierter Bluetooth-Testtrainer'
    : report?.source === 'ble' ? 'Bluetooth-Trainer' : 'MockTrainer'
  if (report?.source === 'ble_gear') return <FixedPowerTestPanel report={report}
    canControl={canControl} sending={sending} confirmed={confirmed} onConfirmed={setConfirmed}
    onStart={() => { void command('start_power_steps') }} onStop={() => { void command('stop') }}
    onImport={onImport} error={error} />
  return <section aria-label="Geführter Trainer-Ersttest">
    <h3>1. Verbinden und Messwerte prüfen</h3>
    <p>Im Importfenster eine Strecke und die Trainerquelle wählen, suchen und vorbereiten.
      Für den echten Trainer beim Doppelklick-Start Bluetooth wählen. Ohne Gerät den Bluetooth-Testtrainer verwenden.
      Eine bereits vorbereitete Mockfahrt zuerst beenden. Für den Leistungsstufentest im Hauptscreen Virtuelle Schaltung mit Trainerlast wählen und nur vorbereiten, nicht die Fahrt starten.</p>
    {!report || report.source === 'mock' || ['finished','fault','disconnected'].includes(report.state)
      ? <button onClick={onImport} disabled={!canControl || sending !== null || report?.status === 'running'}>Strecke und Trainer vorbereiten</button> : null}
    {!sessionId && <p>Noch keine Fahrt vorbereitet.</p>}
    {sessionId && !report && !error && <p role="status">Prüfstatus wird geladen …</p>}
    {error && <p role="alert">{error} Bei unklarem Teststatus aufhören zu treten. Der Server beendet den Test automatisch.</p>}
    {report && <>
      <p><strong>{source}</strong>{report.source === 'ble_test' && ' · Alle Werte und Bestätigungen sind simuliert.'}</p>
      <dl className="training-metrics analysis-metrics">
        <div><dt>Leistung</dt><dd>{metric(report.power_w, 'W')}</dd></div>
        <div><dt>Trittfrequenz</dt><dd>{metric(report.cadence_rpm, 'U/min')}</dd></div>
        <div><dt>Messwertalter</dt><dd>{metric(report.sample_age_s, 's')}</dd></div>
      </dl>
      <p>Zum Start: noch nicht gestartete Fahrt, aktuelle Leistungswerte, 30–120 U/min und höchstens 200 W gemessene Leistung.</p>
      <h3>2. Gemeldete Steuerfähigkeit prüfen</h3>
      <p>{report.capability_note}</p>
      {report.power_range && <p>Gemeldeter Leistungsbereich: {report.power_range.min_w}–{report.power_range.max_w} W,
        Schrittweite {report.power_range.step_w} W.</p>}
      <h3>3. Kurzen Leistungstest ausdrücklich freigeben</h3>
      <p>Einmalige Vorgabe: {report.target_power_w === null ? 'nicht verfügbar' : report.target_power_w + ' W'},
        höchstens 10 Sekunden ab Freigabe zuzüglich begrenzter Befehls-/Stopzeiten. Anschließend Stop und Trennen.
        Bei Verbindungsverlust ist die physische Stopwirkung nicht garantiert: aufhören zu treten.</p>
      <label><input type="checkbox" checked={confirmed} disabled={!canControl || !report.can_start || sending !== null}
        onChange={e => setConfirmed(e.target.checked)} /> Ich sitze auf dem Rad, trete gleichmäßig und gebe diesen einmaligen Leistungstest frei.</label>
      <div className="actions">
        <button disabled={!canControl || !confirmed || !report.can_start || sending !== null} onClick={() => { void command('start') }}>Leistungstest starten</button>
        <button disabled={!canControl || report.status !== 'running' || sending === 'stop'} onClick={() => { void command('stop') }}>Leistungstest sofort beenden</button>
      </div>
      <p role="status">{reasons[report.reason] ?? 'Test wurde wegen eines Fehlers beendet.'}
        {report.status === 'running' && ' Noch ' + Math.ceil(report.remaining_s) + ' s.'}</p>
      {report.stop_confirmed === true && <p>Stop vom Trainer bestätigt. Das bestätigt den Befehl, nicht die gemessene mechanische Stopwirkung.</p>}
      {report.stop_confirmed === false && <p role="alert">Stop nicht bestätigt. Aufhören zu treten und Trainer prüfen.</p>}
      {['finished','fault'].includes(report.status) && <p>Für die nächste Fahrt den Trainer erneut suchen und vorbereiten. Es erfolgt keine automatische Wiederaufnahme.</p>}
    </>}
    <p>Dieser Ersttest schaltet keine Strecken- oder Cog-Steuerung frei. Reale Geräte-/Lastwirkung und Click werden nach Lieferung gesondert geprüft.</p>
  </section>
}
