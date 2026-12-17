import { useEffect, useRef, useState } from 'react'
import { recordTrainerInteraction, scanTrainers, type TrainerChoice } from '../api/trainers'
import { useAccess } from '../features/accessContext'

export default function TrainerSelection({ value, disabled, onChange, onBusy, usedSelection, retryMode }: {
  value: string | null | undefined; disabled: boolean; onChange: (id: string | null | undefined) => void
  onBusy: (busy: boolean) => void; usedSelection?: string | null; retryMode?: 'ble_gear' | 'ble_simulation'
}) {
  const { canControl } = useAccess()
  const [devices, setDevices] = useState<TrainerChoice[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [searched, setSearched] = useState(false)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => { request.current?.abort(); onBusy(false); onChange(null) }, [onBusy, onChange])
  async function scan(mode: TrainerChoice['kind']) {
    if (!canControl || disabled || request.current) return
    const controller = new AbortController()
    request.current = controller; setBusy(true); onBusy(true); setError(null); setDevices([]); onChange(undefined)
    try {
      const found = await scanTrainers(mode, controller.signal)
      if (!controller.signal.aborted) { setDevices(found); setSearched(true) }
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Trainersuche fehlgeschlagen.')
    } finally {
      if (!controller.signal.aborted) { setBusy(false); onBusy(false) }
      if (request.current === controller) request.current = null
    }
  }
  const selectable = devices.some(device => device.id === usedSelection) ? [] : devices
  return <fieldset className="trainer-selection" disabled={!canControl || disabled || busy}>
    <legend>Trainerquelle</legend>
    <label htmlFor="trainer-choice">Trainer für die nächste Fahrt</label>
    <select id="trainer-choice" value={value === undefined ? 'choose' : value ?? ''}
      onChange={e => {
        const id = e.target.value
        recordTrainerInteraction('trainer_selected', id === '' ? 'mock' : selectable.find(d => d.id === id)?.kind)
        onChange(id === 'choose' ? undefined : id || null)
      }}>
      {value === undefined && <option value="choose" disabled>Trainer auswählen</option>}
      <option value="">MockTrainer (Standard)</option>
      {selectable.map(d => <option key={d.id} value={d.id}>{d.name}{d.kind === 'ble_simulation' ? ' · Streckenlast' : d.kind === 'ble_gear' ? ' · Schaltung mit Trainerlast' : ''}</option>)}
    </select>
    <div className="actions">
      <button onClick={() => { void scan('ble_test') }}>Bluetooth-Testtrainer suchen</button>
      <button onClick={() => { void scan('ble') }}>Bluetooth-Geräte suchen</button>
    </div>
    <details open={retryMode === 'ble_simulation' || undefined}>
      <summary>Experimentelle Streckenlast</summary>
      <p className="hint">Dieser Modus steuert den Trainer beim Fahrtstart. Die Steigung ist auf ±3 % begrenzt.
        Beginne mit leichter Last und tritt gleichmäßig. Wähle diesen Modus nur, wenn du den Test am Gerät begleiten kannst.</p>
      <button onClick={() => { void scan('ble_simulation') }}>Trainer mit Streckenlast suchen</button>
    </details>
    <details open={retryMode === 'ble_gear' || undefined}>
      <summary>Virtuelle Schaltung mit Trainerlast</summary>
      <p className="hint">Gang, Kadenz und Strecke steuern die FTMS-Sollleistung. Für den ersten Gerätetest
        auf 300 W und geschätzte 45 Nm begrenzt. Bei niedriger Kadenz wird pausiert.
        Benötigt FTMS-Leistungssteuerung und einen gemeldeten Leistungsbereich ab 0 W.</p>
      <button onClick={() => { void scan('ble_gear') }}>Trainer für virtuelle Schaltung suchen</button>
    </details>
    {busy && <p role="status">Trainer werden gesucht …</p>}
    {!busy && searched && devices.length === 0 && <p>Keine FTMS-Trainer gefunden. Trainer einschalten und erneut suchen.</p>}
    {error && <p role="alert">{error}</p>}
    <p className="hint">Der Testtrainer ist vollständig simuliert. Bluetooth-Geräte benötigen den Start mit --bluetooth.
      Die normale Bluetooth-Suche wählt den Messmodus. Klicke nach der Geräteauswahl auf „Training vorbereiten“.
      Nach einem Vorbereitungsversuch oder nach zwei Minuten musst du erneut suchen und wählen.</p>
  </fieldset>
}
