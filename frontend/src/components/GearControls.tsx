import { useState, type FormEvent } from 'react'
import type { GearConfiguration, GearSelection, ShiftMode, TrainingSession } from '../api/sessions'
import { useAccess } from '../features/accessContext'

export default function GearControls({ session, busy, stale, onShift, onConfigure, onShiftMode, view = 'full' }: {
  view?: 'full' | 'shift' | 'configuration'
  session: TrainingSession; busy: boolean; stale: boolean
  onShift: (selection: GearSelection) => void; onConfigure?: (configuration: GearConfiguration) => void
  onShiftMode?: (mode: ShiftMode) => void
}) {
  const { canControl } = useAccess()
  const [error, setError] = useState<string | null>(null)
  const gear = session.gear
  const allowed = canControl && !busy && !stale && ['ready', 'running'].includes(session.state)
  const configurable = canControl && !busy && !stale && session.state === 'ready'
  const auto = gear.shift_mode === 'auto'
  const autoAvailable = gear.load_strategy !== 'simulation'
  const modeChangeable = canControl && !busy && !stale && ['ready', 'running', 'paused'].includes(session.state)
  const [low, high] = gear.cadence_band
  function configure(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!configurable) return
    const data = new FormData(event.currentTarget)
    const ratios = String(data.get('ratios')).trim().split(/\s+/).map(Number)
    const start = Number(data.get('start'))
    if (ratios.length !== 24 || ratios.some((r, i) => !Number.isFinite(r) || r <= 0 || (i > 0 && ratios[i - 1] >= r))
      || !Number.isInteger(start) || start < 1 || start > 24) {
      setError('Bitte 24 positive, streng steigende Übersetzungen und einen Startgang von 1 bis 24 eingeben.')
      return
    }
    setError(null); onConfigure?.({ ratios, start_gear: start })
  }
  return <section className={"gear-controls gear-" + view} aria-labelledby={view === 'configuration' ? 'gear-config-title' : 'gear-title'}>
    <h3 id={view === 'configuration' ? 'gear-config-title' : 'gear-title'} className={view === 'shift' ? 'sr-only' : ''}>{view === 'configuration' ? 'Getriebeeinstellungen' : 'Virtuelle Gangwahl'}</h3>
    {view !== 'configuration' && onShiftMode && autoAvailable && <div className="shift-mode" role="group" aria-label="Schaltung">
      <button aria-pressed={!auto} disabled={!modeChangeable || !auto} onClick={() => onShiftMode('manual')}>Manuell</button>
      <button aria-pressed={auto} disabled={!modeChangeable || auto} onClick={() => onShiftMode('auto')}>Automatik</button>
    </div>}
    {view !== 'configuration' && <div className="gear-buttons">
      <button aria-label={auto ? 'Ziel-Trittfrequenz erhöhen (leichter)' : 'Einen Gang herunterschalten'}
        disabled={!allowed || (auto ? low >= 105 : gear.number <= gear.min_gear)}
        onClick={() => onShift({ direction: -1 })}>−</button>
      <output aria-label="Aktueller Gang" aria-live="polite">{stale ? 'Unbekannt' : `${auto ? 'Automatik · ' : ''}Gang ${gear.number} / ${gear.max_gear}`}</output>
      <button aria-label={auto ? 'Ziel-Trittfrequenz senken (schwerer)' : 'Einen Gang hochschalten'}
        disabled={!allowed || (auto ? low <= 50 : gear.number >= gear.max_gear)}
        onClick={() => onShift({ direction: 1 })}>+</button>
    </div>}
    {view !== 'configuration' && auto && <p className="cadence-band">Ziel-Trittfrequenz {low}–{high} U/min · „+“ schwerer, „−“ leichter</p>}
    <p>Virtuelle Übersetzung: {stale ? 'Unbekannt' : gear.ratio.toLocaleString('de-DE', { maximumFractionDigits: 4 }) + ' : 1'}
      {session.trainer_type === 'ble_gear' ? ' · Gangabhängige Trainerlast' : session.trainer_type !== 'mock' && ' · RouteRide liest nur Messwerte'}</p>
    {view !== 'shift' && <>
    <p className="hint">{session.trainer_type === 'ble_gear' ? 'Die Gangwahl verändert die Sollleistung beim nächsten gültigen Messtakt. Der Trainer muss den Befehl bestätigen.' : session.trainer_type !== 'mock' ? 'Nur Messwerte: Gänge verändern keinen physischen Widerstand.' : session.load.mode === 'mock_gear'
      ? 'Die Gangwahl wirkt auf den simulierten Mock-Ausgang. Reale Hardwarewirkung ist nicht validiert.'
      : 'Die Gangwahl verändert in der Streckensimulation keine Trainerlast. Gangabhängige Mocklast kann vor Start gewählt werden.'}
      {' '}Schalten funktioniert hier auch ohne Zwift Click; den Click verbindest du unter Trainereinstellungen.</p>
    <details>
      <summary>24 Gänge konfigurieren (vor Trainingsstart)</summary>
      <form onSubmit={configure} key={gear.ratios.join(' ') + ':' + gear.start_gear}>
        <fieldset disabled={!configurable} className="gear-configuration">
          <legend>Getriebekonfiguration</legend>
          <label htmlFor="gear-ratios">24 Übersetzungen: Dezimalpunkt, durch Leerzeichen getrennt</label>
          <textarea id="gear-ratios" name="ratios" rows={4} defaultValue={gear.ratios.join(' ')}
            onChange={() => setError(null)} />
          <label htmlFor="gear-start">Startgang</label>
          <input id="gear-start" name="start" type="number" min={1} max={24} step={1} defaultValue={gear.start_gear} />
          <button type="submit">Getriebe übernehmen</button>
        </fieldset>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
    </details>
    </>}
  </section>
}
