import type { TrainerTest } from '../api/commissioning'

const phase: Record<string, string> = {
  not_started: 'Vorbereitung: Wahoo-App vollständig beenden. Gleichmäßig mit 70–80 U/min treten.',
  starting: 'Steuerung übernehmen. Weiter gleichmäßig treten; die Last beginnt bei 0 W.',
  ramp_50: 'Die Last steigt langsam auf 50 W. Gleichmäßig weiter mit 70–80 U/min treten.',
  hold_50: '50 W halten. Vergleiche die gemessene Leistung mit dem bestätigten Sollwert.',
  ramp_100: 'Die Last steigt langsam auf 100 W. Nicht schalten; Kadenz möglichst gleich halten.',
  hold_100: 'Jetzt 100 W halten. Prüfe, ob sich die Last wie bei Deinem Wahoo-Test anfühlt.',
  return_50: 'Die Last sinkt langsam auf 50 W. Gleichmäßig weiter treten.',
  hold_final50: 'Wieder 50 W: Ist die Entlastung deutlich? Gleich kommt der automatische Stop.',
  ended: 'Der Test ist beendet. Nicht weiter testen, bevor Stop und Trennung geprüft sind.',
}
export default function FixedPowerTestPanel({ report, canControl, sending, confirmed, onConfirmed, onStart, onStop, onImport, error }: {
  report: TrainerTest; canControl: boolean; sending: string | null; confirmed: boolean
  onConfirmed: (value: boolean) => void; onStart: () => void; onStop: () => void
  onImport: () => void; error: string | null
}) {
  const value = (v: number | null | undefined, unit: string) => v == null ? 'Unbekannt' : `${v.toLocaleString('de-DE', { maximumFractionDigits: 1 })} ${unit}`
  return <section className="fixed-power-test" aria-label="100-W-Vergleichstest">
    <h2>100-W-Vergleich mit der Wahoo-App</h2>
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
    <p>0 → 50 W, 10 Sekunden halten, langsam → 100 W, 30 Sekunden halten, langsam → 50 W, 10 Sekunden halten. Danach Stop und Trennen. Gesamtdauer höchstens 90 Sekunden.</p>
    <p>Zum Start frisch mit 70–110 U/min treten. Unter 65 oder über 110 U/min, bei fehlenden/veralteten Daten oder über 200 W Messleistung wird abgebrochen. Nur dieser Test erlaubt bis 15 Nm; die normale Streckenlast ist getrennt auf 300 W und 45 Nm begrenzt.</p>
    {!report.can_start_100w && report.status === 'idle' && <p role="status">Noch nicht startbereit: Die Fahrt darf nur vorbereitet sein. Frische Messwerte und geeigneter Leistungsbereich mit 5-W-Stufen sind erforderlich.</p>}
    <label><input type="checkbox" checked={confirmed} onChange={e => onConfirmed(e.target.checked)} disabled={!canControl || !report.can_start_100w || sending !== null} /> Ich sitze auf dem Rad, trete gleichmäßig und gebe den Test bis 100 W und 15 Nm ausdrücklich frei.</label>
    <div className="actions">
      <button disabled={!canControl || !confirmed || !report.can_start_100w || sending !== null} onClick={onStart}>100-W-Vergleichstest starten</button>
      <button disabled={!canControl || report.status !== 'running' || sending === 'stop'} onClick={onStop}>100-W-Test sofort beenden</button>
    </div>
    {report.status === 'fault' && <p role="alert">Test abgebrochen: {report.reason}. Aufhören zu treten und Verbindung prüfen. Kein automatischer Neustart.</p>}
    {report.status === 'finished' && <p>Test beendet. Die tatsächliche Lastwirkung bitte mit dem Wahoo-Test vergleichen; eine Befehlsbestätigung allein ist kein bestandenes Testergebnis.</p>}
    {report.stop_confirmed === true && <p>Stop bestätigt. Die Dateien werden automatisch im Downloadordner des Trainer-PCs abgeschlossen. Der genaue Pfad steht im Hauptscreen in der Testführung.</p>}
    {report.stop_confirmed === false && <p role="alert">Stop nicht bestätigt. Aufhören zu treten und Trainer prüfen.</p>}
    {error && <p role="alert">{error}</p>}
    {['finished', 'fault', 'disconnected'].includes(report.state) && <button onClick={onImport} disabled={!canControl || sending !== null}>Trainer erneut vorbereiten</button>}
  </section>
}
