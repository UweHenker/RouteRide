import { useEffect, useRef, useState } from 'react'
import { checkTrainer, type TrainerCheckResult } from '../api/trainerCheck'
import { scanTrainers, type ScanChoice } from '../api/trainers'

const number = (v: number | null, unit: string) =>
  v === null ? 'Unbekannt' : v.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' ' + unit

/** Werkzeuge → Trainer prüfen (ADR 0021). Reads only; sends no control commands. */
export default function TrainerCheck({ disabled = false, onBusy }: { disabled?: boolean; onBusy?: (busy: boolean) => void }) {
  const [devices, setDevices] = useState<ScanChoice<'ble_check'>[] | null>(null)
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState<'scan' | 'check' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<TrainerCheckResult | null>(null)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => { onBusy?.(busy !== null) }, [busy, onBusy])

  async function run(kind: 'scan' | 'check') {
    if (request.current) return
    const controller = new AbortController(); request.current = controller
    setBusy(kind); setError(null)
    try {
      if (kind === 'scan') {
        setResult(null); setDevices(null); setSelected('')
        const found = await scanTrainers('ble_check', controller.signal)
        if (controller.signal.aborted) return
        setDevices(found); if (found.length === 1) setSelected(found[0].id)
      } else {
        const checked = await checkTrainer(selected, controller.signal)
        if (controller.signal.aborted) return
        // A selection is used once; a new check needs a new search.
        setResult(checked); setDevices(null); setSelected('')
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Trainerprüfung fehlgeschlagen.')
    } finally {
      if (request.current === controller) { request.current = null; setBusy(null) }
    }
  }

  const decoded = result?.samples.filter(s => s.error === null) ?? []
  const last = decoded.at(-1) ?? null
  return <section aria-label="Trainer prüfen">
    <p>Sucht nach FTMS-Trainern, verbindet nur lesend, zeigt Fähigkeiten, Leistungsbereich und etwa 15 Sekunden Messwerte und trennt danach.
      Es werden <strong>keine Steuerbefehle</strong> gesendet; der Widerstand ändert sich nicht. Zum Ansehen von Messwerten bitte leicht treten.</p>
    <div className="actions">
      <button disabled={disabled || busy !== null} onClick={() => { void run('scan') }}>Trainer suchen</button>
      {devices && devices.length > 0 && <label>Gefundene Trainer
        <select value={selected} disabled={busy !== null} onChange={e => setSelected(e.target.value)}>
          <option value="">Trainer auswählen</option>
          {devices.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select></label>}
      <button disabled={disabled || busy !== null || !selected} onClick={() => { void run('check') }}>Prüfen (etwa 15 s)</button>
    </div>
    {busy === 'scan' && <p role="status">Trainer werden gesucht …</p>}
    {busy === 'check' && <p role="status">Trainer wird lesend geprüft. Bitte leicht treten …</p>}
    {devices && devices.length === 0 && <p>Keine FTMS-Trainer gefunden. Trainer einschalten, andere Apps schließen und erneut suchen.</p>}
    {error && <p role="alert">{error}</p>}
    {result && <>
      <h4>Ergebnis: {result.name}</h4>
      <dl className="training-metrics">
        <div><dt>Leistungsbereich</dt><dd>{result.power_range
          ? `${result.power_range.minimum_w}–${result.power_range.maximum_w} W in ${result.power_range.increment_w}-W-Schritten`
          : result.power_range_error ?? 'Unbekannt'}</dd></div>
        <div><dt>Steuerbare Ziele</dt><dd>{result.features.target.join(', ') || 'Keine'}</dd></div>
        <div><dt>Messgrößen</dt><dd>{result.features.machine.join(', ') || 'Keine'}</dd></div>
        <div><dt>Feature-Bits</dt><dd>Maschine 0x{result.features.machine_bits_hex} · Ziele 0x{result.features.target_bits_hex}</dd></div>
        <div><dt>Messwertpakete</dt><dd>{result.samples.length} empfangen, {result.decoded_samples} lesbar{result.dropped_samples ? `, ${result.dropped_samples} nicht gespeichert` : ''}</dd></div>
        <div><dt>Gesehene Flags</dt><dd>{result.flags_seen.map(f => '0x' + f).join(', ') || 'Keine'}</dd></div>
        <div><dt>Letzte Werte</dt><dd>{last ? `${number(last.power_w, 'W')} · ${number(last.cadence_rpm, 'U/min')} · ${number(last.speed_kmh, 'km/h')}` : 'Keine lesbaren Messwerte'}</dd></div>
        <div><dt>Gesendete Steuerbefehle</dt><dd>{result.writes_sent}</dd></div>
      </dl>
      {result.connection_lost && <p role="alert">Die Verbindung ist während der Prüfung abgebrochen.</p>}
      {result.samples.length === 0 && <p>Keine Messwerte empfangen. Bitte beim nächsten Versuch leicht treten.</p>}
      {result.samples.some(s => s.error) && <p>Einige Pakete konnte RouteRide nicht lesen. Die Rohdaten stehen unten und im Diagnosebericht.</p>}
      <details><summary>Rohdaten ({result.samples.length} Pakete)</summary>
        <table><thead><tr><th>Zeit</th><th>Flags</th><th>Leistung</th><th>Kadenz</th><th>Tempo</th><th>Rohdaten / Hinweis</th></tr></thead>
          <tbody>{result.samples.map((s, i) => <tr key={i}><td>{s.elapsed_s.toLocaleString('de-DE')} s</td><td>{s.flags_hex ? '0x' + s.flags_hex : '–'}</td>
            <td>{number(s.power_w, 'W')}</td><td>{number(s.cadence_rpm, 'U/min')}</td><td>{number(s.speed_kmh, 'km/h')}</td>
            <td><code>{s.raw_hex}</code>{s.error && <> · {s.error}</>}</td></tr>)}</tbody></table>
      </details>
      <p>Das Ergebnis ist im Diagnosebericht unter Werkzeuge → Trainerdiagnose und Bericht enthalten (ohne Gerätename und Adresse).</p>
    </>}
  </section>
}
