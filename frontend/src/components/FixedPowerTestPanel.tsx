import type { TrainerTest } from '../api/commissioning'

const phase: Record<string, string> = {
  not_started: 'Wahoo-App beenden und gleichmäßig mit 70–80 U/min treten.',
  starting: 'RouteRide übernimmt die Steuerung. Gleichmäßig weiter treten.',
  ramp_1: 'Last steigt auf 100 W. Kadenz beibehalten.',
  hold_1: 'Jetzt 100 W halten. Sollwert und Messleistung vergleichen.',
  ramp_2: 'Last steigt auf 150 W. Kadenz beibehalten.',
  hold_2: 'Jetzt 150 W halten. Sollwert und Messleistung vergleichen.',
  ramp_3: 'Last steigt auf 200 W. Kadenz beibehalten.',
  hold_3: 'Jetzt 200 W halten. Sollwert und Messleistung vergleichen.',
  ramp_4: 'Last sinkt auf 150 W. Kadenz beibehalten.',
  hold_4: 'Wieder 150 W halten. Danach folgt der automatische Stop.',
  ended: 'Der Test ist beendet. Stopbestätigung und Protokoll prüfen.',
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
    <dl className="training-metrics">
      <div><dt>Angeforderte Leistung</dt><dd>{value(report.fixed_requested_w, 'W')}</dd></div>
      <div><dt>Bestätigter aktiver Sollwert</dt><dd>{value(report.fixed_confirmed_w, 'W')}</dd></div>
      <div><dt>Gemessene Leistung</dt><dd>{value(report.power_w, 'W')}</dd></div>
      <div><dt>Trittfrequenz</dt><dd>{value(report.cadence_rpm, 'U/min')}</dd></div>
      <div><dt>Messwertalter</dt><dd>{value(report.sample_age_s, 's')}</dd></div>
      <div><dt>Testzeit</dt><dd>{value(report.fixed_elapsed_s, 's')}</dd></div>
    </dl>
    <p>100 → 150 → 200 → 150 W, jeweils 20 Sekunden. RouteRide passt die Last in 5-W-Schritten an. Gleichmäßig treten und den Gang beibehalten. Danach folgen Stop und Trennen.</p>
    <p>Start bei 70–110 U/min. Der Test endet spätestens nach 3 Minuten. Unter 65 oder über 110 U/min, bei fehlenden oder veralteten Daten oder über 230 W Messleistung bricht der Test ab.</p>
    {!report.can_start_power_steps && report.status === 'idle' && <p role="status">Noch nicht startbereit: Die Fahrt darf nur vorbereitet sein. Frische Messwerte und geeigneter Leistungsbereich mit 5-W-Stufen sind erforderlich.</p>}
    <label><input type="checkbox" checked={confirmed} onChange={e => onConfirmed(e.target.checked)} disabled={!canControl || !report.can_start_power_steps || sending !== null} /> Ich sitze auf dem Rad, trete gleichmäßig und gebe den Test bis 200 W und 30 Nm ausdrücklich frei.</label>
    <div className="actions">
      <button disabled={!canControl || !confirmed || !report.can_start_power_steps || sending !== null} onClick={onStart}>Leistungsstufentest starten</button>
      <button disabled={!canControl || report.status !== 'running' || sending === 'stop'} onClick={onStop}>Leistungsstufentest sofort beenden</button>
    </div>
    {report.status === 'fault' && <p role="alert">Test abgebrochen: {report.reason}. Aufhören zu treten und Verbindung prüfen. Kein automatischer Neustart.</p>}
    {report.status === 'finished' && <p>Test beendet. Die tatsächliche Lastwirkung bitte mit dem Wahoo-Test vergleichen; eine Befehlsbestätigung allein ist kein bestandenes Testergebnis.</p>}
    {report.stop_confirmed === true && <p>Stop bestätigt. Die Dateien werden automatisch im Downloadordner des Trainer-PCs abgeschlossen. Der genaue Pfad steht im Hauptscreen in der Testführung.</p>}
    {report.stop_confirmed === false && <p role="alert">Stop nicht bestätigt. Aufhören zu treten und Trainer prüfen.</p>}
    {error && <p role="alert">{error}</p>}
    {['finished', 'fault', 'disconnected'].includes(report.state) && <button onClick={onImport} disabled={!canControl || sending !== null}>Trainer erneut vorbereiten</button>}
  </section>
}
