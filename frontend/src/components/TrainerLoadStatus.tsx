import type { TrainingSession } from '../api/sessions'

const watts = (value: number | null | undefined) => value === null || value === undefined
  ? 'Unbekannt' : value.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' W'

export default function TrainerLoadStatus({ session }: { session: TrainingSession | null }) {
  if (!session || session.trainer_type !== 'ble_gear') return null
  const load = session.load
  const bounded = load.limited_by.includes('torque_limit') || load.limited_by.includes('power_limit')
  const coasting = load.limited_by.includes('coasting') && session.state === 'running'
  return <div className="trainer-load-status" role="status" aria-label="Trainerlast">
    <p>Streckenmodell: ≈ {watts(load.requested_power_w)} · Bestätigter Sollwert: {watts(load.target_power_w)} · Gemessene Leistung: {watts(session.power_w)}.</p>
    <p>Virtuelle Schaltung (ERG): Gang und Streckenprofil bestimmen den Sollwert. Grenzen {load.max_power_w} W / {load.max_torque_nm} Nm, Steigung ±10 %.</p>
    {bounded && <p className="load-limit-notice">Lastgrenze erreicht: Der Streckenbedarf ist höher. Die reale Steigung wird nur teilweise nachgebildet.</p>}
    {load.limited_by.includes('grade_limit') && <p className="load-limit-notice">Steigung über ±10 %: Für die Last wird mit ±10 % gerechnet.</p>}
    {coasting ? <p>Ausrollen / langsames Treten unter 20 U/min: Sollwert 0 W. Die Fahrt läuft weiter. Wer innerhalb von 10 s wieder antritt, fährt mit der vorherigen Last weiter.</p>
      : session.state === 'running' && load.limited_by.includes('rate_limit') && <p>Last wird schrittweise aufgebaut.</p>}
    {session.state === 'ready' && <p className="auto-start-hint"><strong>Einfach lostreten:</strong> Nach 2 s Treten ab 40 U/min startet die Fahrt von selbst.</p>}
    {['ready', 'paused'].includes(session.state) && <p>Start / Fortsetzen mit aktuellen Leistungs- und Kadenzwerten. Gemeldete 0 U/min sind gültig; der Start erfolgt mit 0 W.</p>}
    <p className="hint">Der Sollwert ist vom Trainer quittiert. Die tatsächlich gemessene Leistung kann davon abweichen.</p>
  </div>
}
