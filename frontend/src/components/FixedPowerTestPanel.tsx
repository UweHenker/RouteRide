import type { TrainerTest } from '../api/commissioning'

const phase: Record<string, string> = {
  not_started: 'Wahoo-App beenden und gleichmäßig mit 70–80 U/min treten.',
  starting: 'RouteRide übernimmt die Steuerung. Gleichmäßig weiter treten.',
  ramp_1: 'Last steigt auf 100 W. Kadenz beibehalten.',
  hold_1: 'Jetzt 100 W halten. Messleistung sollte nach etwa 10 s bei 95–105 W liegen.',
  ramp_2: 'Last steigt auf 150 W. Kadenz beibehalten.',
  hold_2: 'Jetzt 150 W halten. Messleistung sollte nach etwa 10 s bei 143–158 W liegen.',
  ramp_3: 'Last steigt auf 200 W. Kadenz beibehalten.',
  hold_3: 'Kurz 200 W halten. Messleistung sollte bei 190–210 W liegen.',
  ramp_4: 'Last sinkt auf 150 W. Kadenz beibehalten.',
  hold_4: 'Wieder 150 W halten. Die Last muss spürbar nachlassen. Danach folgt der automatische Stop.',
  ended: 'Der Test ist beendet. Stopbestätigung und Protokoll prüfen.',
}
const reasons: Record<string, string> = {
  telemetry_unsafe: 'Kadenz, Messleistung oder Datenfrische außerhalb der Grenzen',
  time_limit: 'Zeitlimit von 12 Minuten erreicht',
  command_failed: 'Trainer hat einen Sollwert nicht bestätigt',
  disconnect_failed: 'Trennen fehlgeschlagen',
  cancelled: 'Programm wurde beendet',
}
const DEFAULT_PROGRAMME = [
  { target_w: 100, hold_s: 180 }, { target_w: 150, hold_s: 180 },
  { target_w: 200, hold_s: 60 }, { target_w: 150, hold_s: 120 },
]
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
const duration = (s: number) => s % 60 === 0 ? `${s / 60} min` : `${s} s`

function StageGuide({ report }: { report: TrainerTest }) {
  const programme = report.fixed_programme ?? DEFAULT_PROGRAMME
  const stage = report.fixed_stage ?? null
  const holding = (report.fixed_phase ?? '').startsWith('hold_')
  const remaining = report.fixed_hold_remaining_s
  return <div className="fixed-power-stages">
    {report.status === 'running' && stage !== null && <p className="test-instruction" aria-live="polite">
      Stufe {stage} von {programme.length}: {programme[stage - 1]?.target_w} W
      {holding && remaining != null ? ` · noch ${clock(remaining)} min` : ' · Last wird angepasst'}
      {report.fixed_next_target_w != null && !holding ? ` · nächster Sollwert ${report.fixed_next_target_w} W` : ''}
    </p>}
    {report.fixed_soft_limit && <p role="alert">Kadenz oder Leistung außerhalb des Bereichs. Gleichmäßig 70–80 U/min treten; nach 3 s bricht der Test sonst ab.</p>}
    <ol aria-label="Ablauf">
      {programme.map((s, i) => <li key={i} aria-current={stage === i + 1 ? 'step' : undefined}>
        {stage === i + 1 ? <strong>{s.target_w} W · {duration(s.hold_s)}</strong> : `${s.target_w} W · ${duration(s.hold_s)}`}
      </li>)}
    </ol>
  </div>
}

function StageResults({ report }: { report: TrainerTest }) {
  const results = report.fixed_stage_results ?? []
  if (!results.length) return null
  const watt = (v: number | null) => v == null ? '–' : `${v.toLocaleString('de-DE', { maximumFractionDigits: 1 })} W`
  return <table className="fixed-power-results" aria-label="Auswertung je Stufe">
    <caption>Messleistung je Stufe (ab {report.fixed_settle_s ?? 10} s nach Erreichen des Sollwerts)</caption>
    <thead><tr><th>Stufe</th><th>Soll</th><th>Mittel gemessen</th><th>Min–Max</th><th>Abweichung</th><th>Bewertung</th></tr></thead>
    <tbody>{results.map(r => <tr key={r.stage}>
      <td>{r.stage}</td><td>{r.target_w} W</td><td>{watt(r.mean_w)}</td>
      <td>{r.min_w == null ? '–' : `${watt(r.min_w)} – ${watt(r.max_w)}`}</td>
      <td>{r.deviation_w == null ? '–' : `${r.deviation_w > 0 ? '+' : ''}${watt(r.deviation_w)}`}</td>
      <td>{r.within_tolerance == null ? 'noch keine Werte' : r.within_tolerance ? `im Rahmen (±${r.tolerance_w.toLocaleString('de-DE')} W)` : `außerhalb ±${r.tolerance_w.toLocaleString('de-DE')} W`}</td>
    </tr>)}</tbody>
  </table>
}

export default function FixedPowerTestPanel({ report, canControl, sending, confirmed, onConfirmed, onStart, onStop, onImport, error }: {
  report: TrainerTest; canControl: boolean; sending: string | null; confirmed: boolean
  onConfirmed: (value: boolean) => void; onStart: () => void; onStop: () => void
  onImport: () => void; error: string | null
}) {
  const value = (v: number | null | undefined, unit: string) => v == null ? 'Unbekannt' : `${v.toLocaleString('de-DE', { maximumFractionDigits: 1 })} ${unit}`
  return <section className="fixed-power-test" aria-label="Leistungsstufentest">
    <h2>Leistungsstufentest</h2>
    <p>Nur auf dem Rad starten. Die Wahoo-App und andere Trainerprogramme vorher vollständig beenden.</p>
    <p className="test-instruction" role="status">{phase[report.fixed_phase ?? 'not_started'] ?? 'Teststatus prüfen.'}</p>
    <StageGuide report={report} />
    <label><input type="checkbox" checked={confirmed} onChange={e => onConfirmed(e.target.checked)} disabled={!canControl || !report.can_start_power_steps || sending !== null} /> Ich sitze auf dem Rad, trete gleichmäßig und gebe den Test bis 200 W und 30 Nm ausdrücklich frei.</label>
    <div className="actions">
      <button disabled={!canControl || !confirmed || !report.can_start_power_steps || sending !== null} onClick={onStart}>Leistungsstufentest starten</button>
      <button disabled={!canControl || report.status !== 'running' || sending === 'stop'} onClick={onStop}>Leistungsstufentest sofort beenden</button>
    </div>
    <dl className="training-metrics">
      <div><dt>Angeforderte Leistung</dt><dd>{value(report.fixed_requested_w, 'W')}</dd></div>
      <div><dt>Bestätigter aktiver Sollwert</dt><dd>{value(report.fixed_confirmed_w, 'W')}</dd></div>
      <div><dt>Gemessene Leistung</dt><dd>{value(report.power_w, 'W')}</dd></div>
      <div><dt>Trittfrequenz</dt><dd>{value(report.cadence_rpm, 'U/min')}</dd></div>
      <div><dt>Messwertalter</dt><dd>{value(report.sample_age_s, 's')}</dd></div>
      <div><dt>Testzeit</dt><dd>{value(report.fixed_elapsed_s, 's')}</dd></div>
    </dl>
    <StageResults report={report} />
    <p>100 W 3 min → 150 W 3 min → 200 W 1 min → 150 W 2 min, insgesamt etwa 10 Minuten. RouteRide passt die Last in 5-W-Schritten pro Sekunde an. Gleichmäßig treten und den Gang beibehalten. Danach folgen Stop und Trennen.</p>
    <p>Start bei 70–110 U/min. Der Test endet spätestens nach 12 Minuten. Sofortiger Abbruch unter 55 oder über 120 U/min, über 260 W Messleistung oder bei fehlenden oder veralteten Daten. Unter 65 oder über 110 U/min oder über 230 W bricht er nach 3 Sekunden ab.</p>
    {!report.can_start_power_steps && report.status === 'idle' && <p role="status">Noch nicht startbereit: Die Fahrt darf nur vorbereitet sein. Frische Messwerte und geeigneter Leistungsbereich mit 5-W-Stufen sind erforderlich.</p>}
    {report.status === 'fault' && <p role="alert">Test abgebrochen: {reasons[report.reason] ?? report.reason} ({report.reason}). Aufhören zu treten und Verbindung prüfen. Kein automatischer Neustart.</p>}
    {report.status === 'finished' && <p>Test beendet. Die tatsächliche Lastwirkung bitte mit dem Wahoo-Test vergleichen; eine Befehlsbestätigung allein ist kein bestandenes Testergebnis.</p>}
    {report.stop_confirmed === true && <p>Stop bestätigt. Die Dateien werden automatisch im Downloadordner des Trainer-PCs abgeschlossen. Der genaue Pfad steht im Hauptscreen in der Testführung.</p>}
    {report.stop_confirmed === false && <p role="alert">Stop nicht bestätigt. Aufhören zu treten und Trainer prüfen.</p>}
    {error && <p role="alert">{error}</p>}
    {['finished', 'fault', 'disconnected'].includes(report.state) && <button onClick={onImport} disabled={!canControl || sending !== null}>Trainer erneut vorbereiten</button>}
  </section>
}
