import type { LoadMode, TrainingSession } from '../api/sessions'
import { useAccess } from '../features/accessContext'

const reasons: Record<string, string> = { starting: 'Anlauf bei null', downhill: 'Keine aktive Antriebsleistung bergab',
  low_cadence: 'Kadenzschutz', torque_limit: 'Drehmomentgrenze', power_limit: 'Leistungsgrenze', rate_limit: 'Rampe', safety_reduction: 'Sicherheitsreduzierung' }
export default function LoadControls({ session, busy, stale, onMode }: {
  session: TrainingSession; busy: boolean; stale: boolean; onMode: (mode: LoadMode) => void
}) {
  const { canControl } = useAccess()
  const load = session.load
  const metric = (value: number | null, unit: string) => stale || value === null
    ? 'Unbekannt' : (value > 1e6 ? value.toExponential(2).replace('.', ',') : value.toLocaleString('de-DE', { maximumFractionDigits: 2 })) + ' ' + unit
  if (session.trainer_type === 'ble_gear') return <section><h3>Gangabhängige Trainerlast</h3>
    <p>FTMS-Sollleistung aus Strecke, virtuellem Gang und Kadenz. Maximal 300 W,
      geschätztes Kurbelmoment 45 Nm und 1 Nm/s. Nach oben zusätzlich höchstens 20 W/s.
      Der Trainer begrenzt den Sollwert zusätzlich auf sein gemeldetes Leistungsraster.</p>
    <dl className="training-metrics">
      <div><dt>Berechnetes Kurbelmoment</dt><dd>{metric(load.raw_torque_nm, 'Nm')}</dd></div>
      <div><dt>Geschätztes Sollmoment</dt><dd>{metric(load.applied_torque_nm, 'Nm')}</dd></div>
      <div><dt>Bestätigte Sollleistung</dt><dd>{metric(load.target_power_w, 'W')}</dd></div>
    </dl>
    <p>Letzter Lastbefehl für {stale || load.command_gear === null ? 'keinen Gang' : 'Gang ' + load.command_gear}.</p>
  </section>
  if (session.trainer_type === 'ble_simulation') return <section><h3>Laststrategie</h3><p>Experimentelle FTMS-Streckenlast, begrenzt auf ±3 %. Der virtuelle Gang ändert die Last nicht.</p></section>
  if (session.trainer_type !== 'mock') return <section><h3>Laststrategie</h3><p>Nur Messwerte: keine Widerstandssteuerung, keine gangabhängige Last.</p></section>
  return <section aria-labelledby="load-title" className="load-controls">
    <h3 id="load-title">Laststrategie</h3>
    <label htmlFor="load-mode">Lastmodus dieser Einheit</label>
    <select id="load-mode" value={load.mode} disabled={!canControl || busy || stale || session.state !== 'ready'}
      onChange={event => onMode(event.target.value as LoadMode)}>
      <option value="simulation">Streckensimulation</option>
      <option value="mock_gear">Gangabhängige Mocklast (experimentell)</option>
    </select>
    <p className="hint">Vor Trainingsstart ausdrücklich wählen. Reale Trainer-/Cog-Wirkung ist nicht validiert.</p>
    {load.mode === 'mock_gear' && <>
      <p>Nur MockTrainer. Die Messwertfolge bleibt simuliert und reagiert nicht auf den Sollwert.
        Für Start/Fortsetzen und die laufende Regelung werden bekannte Kadenz und Leistung benötigt.</p>
      <dl className="training-metrics">
        <div><dt>Berechnetes Kurbelmoment</dt><dd>{metric(load.raw_torque_nm, 'Nm')}</dd></div>
        <div><dt>Bestätigtes Mockmoment</dt><dd>{metric(load.applied_torque_nm, 'Nm')}</dd></div>
        <div><dt>Mock-Sollwert</dt><dd>{metric(load.target_power_w, 'W')}</dd></div>
      </dl>
      <p>Letzter bestätigter Mockbefehl: {stale || load.command_gear === null ? 'Keiner' : `Gang ${load.command_gear}`}.
        Schaltänderungen werden beim nächsten gültigen Datentakt berücksichtigt.</p>
      {!stale && load.limited_by.length > 0 && <p>Begrenzung: {load.limited_by.map(flag => reasons[flag] ?? flag).join(', ')}</p>}
      <p className="hint">Softwaregrenzen: 25 Nm, 300 W und 5 Nm/s. Schutzreduzierungen und Stop können Last sofort absenken.
        Modell-Radhalbmesser 0,35 m; dies sind keine gemessenen Gerätegrenzen.</p>
    </>}
  </section>
}
