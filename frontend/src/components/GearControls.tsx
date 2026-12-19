import type { TrainingSession } from '../api/sessions'

/** Gear display of the virtual gearbox (ADR 0023, ADR 0027). Shifting is done by the automatic
 * gearbox or the Zwift Click; there are no on-screen shift buttons (#173, ADR 0041). */
export default function GearControls({ session, stale }: { session: TrainingSession; stale: boolean }) {
  const gear = session.gear
  const auto = gear.shift_mode === 'auto'
  const [low, high] = gear.cadence_band
  const resume = gear.auto_resume_s
  const countdown = !stale && !auto && resume !== null
  return <section className="gear-controls gear-shift" aria-labelledby="gear-title">
    <h3 id="gear-title" className="sr-only">Virtuelle Gangwahl</h3>
    <div className="gear-display">
      <output aria-label="Aktueller Gang" aria-live="polite" className="gear-value">{stale ? 'Unbekannt' : <>
        {(auto || resume !== null) && <><span className="gear-mode">{auto ? 'Automatik ·' : 'Manuell ·'}</span> </>}
        <span className="gear-label">Gang</span> <span className="gear-number">{gear.number}</span> <span className="gear-max">/ {gear.max_gear}</span>
      </>}</output>
      {/* Same line as the gear (#173); outside the live region so the seconds are not read aloud. */}
      {countdown && <span className="auto-countdown">
        <span className="gear-label">· Automatik in</span> <strong>{Math.ceil(resume)}</strong> <span className="gear-max">s</span></span>}
    </div>
    {countdown && <p className="auto-countdown-hint">früher bei über {high} U/min</p>}
    {!stale && auto && <p className="cadence-band">
      Automatik schaltet nach Trittfrequenz und Last: schwerer über {high} U/min oder schon ab 80 U/min bei unter 100 W; leichter unter {low} U/min oder schon unter 75 U/min ab 180 W. Nach einem Schaltvorgang am Zwift Click übernimmt die Automatik nach 10 s wieder.</p>}
  </section>
}
