import type { GearSelection, TrainingSession } from '../api/sessions'
import { useAccess } from '../features/accessContext'

/** Virtual gear shifting with the automatic gearbox (ADR 0023); 30 gears of the rider's bike (ADR 0027). */
export default function GearControls({ session, busy, stale, onShift }: {
  session: TrainingSession; busy: boolean; stale: boolean
  onShift: (selection: GearSelection) => void
}) {
  const { canControl } = useAccess()
  const gear = session.gear
  const allowed = canControl && !busy && !stale && ['ready', 'running'].includes(session.state)
  const auto = gear.shift_mode === 'auto'
  const [low, high] = gear.cadence_band
  const resume = gear.auto_resume_s
  return <section className="gear-controls gear-shift" aria-labelledby="gear-title">
    <h3 id="gear-title" className="sr-only">Virtuelle Gangwahl</h3>
    <div className="gear-buttons">
      <button aria-label="Einen Gang herunterschalten" disabled={!allowed || gear.number <= gear.min_gear}
        onClick={() => onShift({ direction: -1 })}>−</button>
      <output aria-label="Aktueller Gang" aria-live="polite" className="gear-display">{stale ? 'Unbekannt' : <>
        {(auto || resume !== null) && <><span className="gear-mode">{auto ? 'Automatik ·' : 'Manuell ·'}</span> </>}
        <span className="gear-line"><span className="gear-label">Gang</span> <span className="gear-number">{gear.number}</span> <span className="gear-max">/ {gear.max_gear}</span></span>
      </>}</output>
      <button aria-label="Einen Gang hochschalten" disabled={!allowed || gear.number >= gear.max_gear}
        onClick={() => onShift({ direction: 1 })}>+</button>
    </div>
    {!stale && auto && <p className="cadence-band">
      Automatik schaltet nach Trittfrequenz und Last: schwerer über {high} U/min oder schon ab 80 U/min bei unter 100 W; leichter unter {low} U/min oder schon unter 75 U/min ab 180 W. Selbst schalten übernimmt für 10 s.</p>}
    {!stale && !auto && resume !== null && <p className="auto-countdown">
      Automatik in <strong>{Math.ceil(resume)} s</strong>
      <span>früher bei über {high} U/min</span></p>}
  </section>
}
