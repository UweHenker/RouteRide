import type { TrainingSession } from '../api/sessions'

const watts = (value: number | null | undefined) => value === null || value === undefined
  ? 'Unbekannt' : value.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' W'

export default function TrainerLoadStatus({ session }: { session: TrainingSession | null }) {
  if (!session || !['ble_gear', 'ble_simulation'].includes(session.trainer_type)) return null
  if (session.trainer_type === 'ble_simulation') return <div className="trainer-load-status" role="status" aria-label="Trainerlast">
    <p>Bestätigte Trainersteigung: {session.applied_grade_pct === null ? 'Unbekannt' : session.applied_grade_pct.toLocaleString('de-DE') + ' %'}.</p>
    <p>Streckenlast (SIM): Der Trainer regelt die Bremse. Die virtuelle Gangwahl verändert diesen Modus nicht. Testgrenze ±3 %.</p>
    {Math.abs((session.grade_pct ?? 0) * session.settings.grade_factor) > 3 && <p>Streckensteigung über der Testgrenze: Die reale Steigung wird nur teilweise nachgebildet.</p>}
    {session.reason === 'coasting' && <p>Ausrollen: Die Fahrt läuft weiter. Bei Gefälle kann die berechnete Geschwindigkeit steigen.</p>}
  </div>
  const load = session.load
  const bounded = load.limited_by.includes('torque_limit') || load.limited_by.includes('power_limit')
  const coasting = load.limited_by.includes('coasting') && session.state === 'running'
  return <div className="trainer-load-status" role="status" aria-label="Trainerlast">
    <p>Streckenmodell: ≈ {watts(load.requested_power_w)} · Bestätigter Sollwert: {watts(load.target_power_w)} · Gemessene Leistung: {watts(session.power_w)}.</p>
    <p>Virtuelle Schaltung (ERG): Gang und Streckenprofil bestimmen den Sollwert. Testgrenzen {load.max_power_w} W / {load.max_torque_nm} Nm.</p>
    {bounded && <p className="load-limit-notice">Testgrenze erreicht: Der Streckenbedarf ist höher. Die reale Steigung wird nur teilweise nachgebildet.</p>}
    {coasting ? <p>Ausrollen / langsames Treten unter 20 U/min: Sollwert 0 W. Die Fahrt läuft weiter.</p>
      : session.state === 'running' && load.limited_by.includes('rate_limit') && <p>Last wird schrittweise aufgebaut.</p>}
    {['ready', 'paused'].includes(session.state) && <p>Start / Fortsetzen mit aktuellen Leistungs- und Kadenzwerten. Gemeldete 0 U/min sind gültig; der Start erfolgt mit 0 W.</p>}
    <p className="hint">Der Sollwert ist vom Trainer quittiert. Die tatsächlich gemessene Leistung kann davon abweichen.</p>
  </div>
}
