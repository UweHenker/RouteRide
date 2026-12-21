import type { TrainingSession } from '../api/sessions'
import { clickChip } from '../features/cockpit'

/** Virtual gearbox of the cockpit (#206, ADR 0023, ADR 0027, ADR 0051). Display only: shifting is done by
 * the automatic gearbox or the Zwift Click; there are no on-screen shift buttons (#173, ADR 0041). Gear,
 * gear count, ratio, mode and Click state come from the session state of the backend. */
export default function GearControls({ session, stale }: { session: TrainingSession; stale: boolean }) {
  const gear = session.gear
  const auto = gear.shift_mode === 'auto'
  const high = gear.cadence_band[1]
  const resume = gear.auto_resume_s
  const countdown = !stale && !auto && resume !== null
  const click = clickChip(session, stale)
  const steps = Array.from({ length: gear.max_gear }, (_, index) => index + 1)
  return <section className="gear-controls gear-shift cockpit-card" aria-labelledby="gear-title">
    <div className="card-heading">
      <h3 id="gear-title" className="card-title">Virtuelles Getriebe</h3>
      <span className={`mode-badge${auto ? ' mode-auto' : ''}`}>{stale ? 'Modus unbekannt' : auto ? 'Automatik' : 'Manuell'}</span>
    </div>
    <div className="gear-display">
      <output aria-label="Aktueller Gang" aria-live="polite" className="gear-value">{stale ? 'Unbekannt' : <>
        <span className="gear-label">Gang</span> <span className="gear-number">{gear.number}</span> <span className="gear-max">/ {gear.max_gear}</span>
      </>}</output>
      {/* Same line as the gear (#173); outside the live region so the seconds are not read aloud. */}
      {countdown && <span className="auto-countdown">
        <span className="gear-label">· Automatik in</span> <strong>{Math.ceil(resume)}</strong> <span className="gear-max">s</span></span>}
    </div>
    <div className="gear-ladder" aria-hidden="true">
      {steps.map(step => <span key={step} className={!stale && step <= gear.number ? 'gear-step gear-step-on' : 'gear-step'} />)}
    </div>
    <div className="gear-footer">
      <span>{stale ? 'Übersetzung unbekannt' : `Übersetzung ≈ ${gear.ratio.toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}</span>
      <span className={`tone-${click.tone}`}>Zwift Click · {click.value}</span>
    </div>
    {countdown && <p className="auto-countdown-hint">früher bei über {high} U/min</p>}
  </section>
}
