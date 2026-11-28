import { useState } from 'react'
import type { MockInputs, TrainingSession } from '../api/sessions'

export default function MockTrainerControls({ session, disabled, onApply }: {
  session: TrainingSession; disabled: boolean
  onApply: (values: MockInputs) => Promise<TrainingSession | undefined>
}) {
  const [power, setPower] = useState(session.mock_inputs?.power_w?.toString() ?? '')
  const [cadence, setCadence] = useState(session.mock_inputs?.cadence_rpm?.toString() ?? '')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const locked = disabled || pending || session.trainer_type !== 'mock'
    || !['ready', 'running', 'paused'].includes(session.state)
  async function apply(values: MockInputs) {
    if (locked) return
    if (!Number.isFinite(values.power_w) || values.power_w < 0 || values.power_w > 1000
      || !Number.isFinite(values.cadence_rpm) || values.cadence_rpm < 0 || values.cadence_rpm > 220) {
      setError('Bitte 0 bis 1000 W und 0 bis 220 U/min eingeben.'); return
    }
    setPending(true); setError(null)
    try { await onApply(values) }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Mock-Werte konnten nicht übernommen werden.') }
    finally { setPending(false) }
  }
  return <section aria-labelledby="mock-input-title">
    <h3 id="mock-input-title">Leistung und Kadenz simulieren</h3>
    <p>Nur synthetische Messwerte dieser Fahrt. Die Wattzahl treibt die Fahrphysik an;
      die Kadenz beeinflusst die gangabhängige Mocklast. Keine reale Hardwaresteuerung.</p>
    <p>Aktuelle Vorgabe: {session.mock_inputs?.power_w ?? 'Unbekannt'} W / {session.mock_inputs?.cadence_rpm ?? 'Unbekannt'} U/min.
      Neue Werte erscheinen mit dem nächsten Messwerttakt.</p>
    <form onSubmit={event => {
      event.preventDefault()
      if (!power.trim() || !cadence.trim()) { setError('Bitte beide Mock-Werte eingeben.'); return }
      void apply({ power_w: Number(power), cadence_rpm: Number(cadence) })
    }}>
      <fieldset disabled={locked} className="settings-fields">
        <legend>Mock-Vorgaben</legend>
        <label>Mock-Leistung (W)
          <input type="number" min="0" max="1000" step="any" required value={power} onChange={e => setPower(e.target.value)} />
        </label>
        <label>Leistungsregler
          <input type="range" min="0" max="1000" step="1" value={Number(power) || 0} onChange={e => setPower(e.target.value)} />
        </label>
        <label>Mock-Kadenz (U/min)
          <input type="number" min="0" max="220" step="any" required value={cadence} onChange={e => setCadence(e.target.value)} />
        </label>
        <label>Kadenzregler
          <input type="range" min="0" max="220" step="1" value={Number(cadence) || 0} onChange={e => setCadence(e.target.value)} />
        </label>
        <button type="submit">Mock-Werte übernehmen</button>
      </fieldset>
    </form>
    <fieldset disabled={locked}>
      <legend>Schnelle Vorgaben</legend>
      <div className="actions">
        <button onClick={() => { void apply({ power_w: 150, cadence_rpm: 80 }) }}>Anfahren · 150 W</button>
        <button onClick={() => { void apply({ power_w: 0, cadence_rpm: 0 }) }}>Ausrollen · 0 W</button>
        <button onClick={() => { void apply({ power_w: 300, cadence_rpm: 100 }) }}>Schneller · 300 W</button>
      </div>
    </fieldset>
    {session.state === 'paused' && <p>Training bleibt pausiert. Zum Weiterfahren ausdrücklich „Fortsetzen“ wählen.</p>}
    {error && <p role="alert">{error}</p>}
  </section>
}
