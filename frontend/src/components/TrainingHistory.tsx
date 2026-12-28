import { trainerLabels } from '../api/trainers'
import TrainingAnalysis from './TrainingAnalysis'
import FITDownload from './FITDownload'
import { useEffect, useState } from 'react'
import { listHistory, loadHistory, type HistoryDetail, type HistoryPage, type HistorySample, type HistoryStatus } from '../api/history'

const statuses: Record<HistoryStatus, string> = { active: 'Aufzeichnung läuft', completed: 'Ziel erreicht', stopped: 'Manuell beendet',
  fault: 'Mit Fehler beendet', interrupted: 'Unterbrochen', recording_error: 'Aufzeichnung unvollständig' }
const distance = (m: number) => (m / 1000).toLocaleString('de-DE', { minimumFractionDigits: 3, maximumFractionDigits: 3 }) + ' km'
const duration = (s: number) => [Math.floor(s / 3600), Math.floor(s / 60) % 60, Math.floor(s) % 60].map(v => String(v).padStart(2, '0')).join(':')
const when = (s: string) => new Date(s).toLocaleString('de-DE')

export function HistoryChart({ samples, field, title, unit, scale = 1 }: {
  samples: HistorySample[]; field: 'power_w' | 'cadence_rpm' | 'virtual_speed_mps' | 'heart_rate_bpm'; title: string; unit: string; scale?: number
}) {
  const known = samples.filter(s => s.state === 'running' && s[field] !== null && s[field] !== undefined)
  const maxTime = Math.max(1, ...samples.map(s => s.elapsed_s))
  const maxValue = Math.max(1, ...known.map(s => s[field]! * scale))
  let path = ''; let connected = false
  for (const s of samples) {
    if (s.state !== 'running' || s[field] === null || s[field] === undefined) { connected = false; continue }
    const x = 45 + 540 * s.elapsed_s / maxTime, y = 145 - 125 * s[field]! * scale / maxValue
    path += `${connected ? ' L' : ' M'}${x.toFixed(2)},${y.toFixed(2)}`; connected = true
  }
  return <figure className="history-chart">
    <figcaption>{title} ({unit})</figcaption>
    {known.length > 0 ? <svg role="img" aria-label={`${title} über aktive Trainingszeit`} viewBox="0 0 600 180">
      <path d="M45,15 V145 H585" className="history-axis" />
      <text x="4" y="20">{maxValue.toLocaleString('de-DE', { maximumFractionDigits: 1 })}</text>
      <text x="5" y="145">0</text><text x="45" y="170">00:00:00</text><text x="490" y="170">{duration(maxTime)}</text>
      <path d={path} className="history-line" />
      {known.map(s => <circle key={s.sequence} cx={45 + 540 * s.elapsed_s / maxTime}
        cy={145 - 125 * s[field]! * scale / maxValue} r="2" fill="#222" />)}
    </svg> : <p>Keine gültigen Verlaufswerte vorhanden.</p>}
  </figure>
}

export default function TrainingHistory({ revision = '' }: { revision?: string }) {
  const [page, setPage] = useState<HistoryPage | null>(null)
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<HistoryDetail | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setBusy(true); setError(null); setPage(null); setDetail(null)
      void Promise.all([listHistory(offset, controller.signal), selected ? loadHistory(selected, controller.signal) : Promise.resolve(null)])
        .then(([result, chosen]) => { if (!controller.signal.aborted) { setPage(result); setDetail(chosen) } })
        .catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Historie nicht erreichbar.') })
        .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    }, 300)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [offset, selected, attempt, revision])
  return <section aria-label="Aufgezeichnete Trainingseinheiten" className="training-history">
    <p>Lokale Aufzeichnungen ab Trainingsstart. Zeiten in den Diagrammen sind aktive Trainingszeit; Pausen und fehlende Werte unterbrechen die Linien.</p>
    <button disabled={busy} onClick={() => setAttempt(v => v + 1)}>Historie aktualisieren</button>
    {busy && <p>Historie wird geladen …</p>}
    {error && <p role="alert">{error}</p>}
    {page?.recording_error && <p role="alert">Eine Aufzeichnung konnte nicht vollständig gespeichert werden. Bitte lokalen Speicher prüfen. Betroffene Fahrten sind unvollständig oder fehlen.</p>}
    {page && <>
      {page.sessions.length === 0 ? <p>Noch keine Trainingseinheiten aufgezeichnet.</p> : <ul className="history-list">
        {page.sessions.map(s => <li key={s.id}>
          <strong>{s.route_name}</strong> · {when(s.started_at)} · {trainerLabels[s.trainer_type]}<br />
          {statuses[s.status]} · {distance(s.distance_m)} · {duration(s.elapsed_s)}{' '}
          <button aria-pressed={selected === s.id} onClick={() => setSelected(s.id)}>Details zu {when(s.started_at)}</button>
        </li>)}
      </ul>}
      <div className="history-pages">
        <button disabled={busy || offset === 0} onClick={() => { setSelected(null); setOffset(v => Math.max(0, v - 25)) }}>Vorherige Trainingsseite</button>
        <button disabled={busy || page.next_offset === null} onClick={() => { setSelected(null); setOffset(page.next_offset!) }}>Weitere Trainingseinheiten</button>
      </div>
    </>}
    {detail && detail.session.id === selected && <section aria-labelledby="history-detail-title">
      <h3 id="history-detail-title">Training: {detail.session.route_name}</h3>
      <p>{statuses[detail.session.status]} · {distance(detail.session.distance_m)} · {duration(detail.session.elapsed_s)} · {trainerLabels[detail.session.trainer_type]}</p>
      <p>Beginn: {when(detail.session.started_at)} · Ende: {detail.session.ended_at ? when(detail.session.ended_at) : 'Noch offen'}.
        Track {detail.session.track_index + 1}, Abschnitt {detail.session.segment_index + 1} · {detail.session.last_sequence} Datensätze.</p>
      <p>Grund: {detail.session.reason}. Lastmodus: {detail.session.load_mode === 'ftms_gear' ? 'Gangabhängige FTMS-Trainerlast' : detail.session.load_mode === 'mock_gear' ? 'Gangabhängige Mocklast' : 'Streckensimulation'}.</p>
      <p>Feste Einstellungen: Fahrer {detail.session.settings.rider_mass_kg} kg, Fahrrad {detail.session.settings.bike_mass_kg} kg,
        Crr {detail.session.settings.crr}, Steigungsfaktor {detail.session.settings.grade_factor} (Revision {detail.session.settings.revision}).
        Startgang {detail.session.gearbox.start_gear}; Übersetzungen: {detail.session.gearbox.ratios.join(' / ')}.</p>
      <p>{detail.session.trainer_type === 'wifi_gear' ? 'WLAN-Messwerte mit gangabhängiger FTMS-Leistungssteuerung.' : detail.session.trainer_type === 'ble_gear' ? 'Bluetooth-Messwerte mit gangabhängiger FTMS-Leistungssteuerung.' : detail.session.trainer_type === 'ble_simulation' ? 'Bluetooth-Messwerte mit experimenteller FTMS-Streckenlast.' : detail.session.trainer_type === 'ble' ? 'Bluetooth-Messwerte; keine Widerstandssteuerung.' : 'Simulierte Sensorwerte, keine bestätigte reale Trainerwirkung.'} Nach einem Serverabbruch reicht die Aufzeichnung nur bis zum letzten gespeicherten Datensatz.</p>
      {detail.session.status !== 'active' ? <div className="actions">
        <a className="history-download" href={`/api/v1/history/${detail.session.id}/csv`}>CSV herunterladen</a>
        <FITDownload key={detail.session.id} sessionId={detail.session.id} />
      </div> : <p>CSV und FIT sind nach Abschluss der Fahrt verfügbar.</p>}
      <p>FIT enthält Messwerte und vorhandene virtuelle Streckenpositionen. Ältere Aufzeichnungen
        ohne gespeicherte Positionen werden ohne GPS exportiert. CSV enthält weiterhin alle Felder.</p>
      {detail.preview_reduced && <p>Vorschau auf höchstens 1.000 Stützpunkte reduziert; CSV enthält alle gespeicherten Datensätze. Lücken bleiben sichtbar, Spitzen können fehlen.</p>}
      {detail.session.status !== 'active' && <TrainingAnalysis key={`${detail.session.id}:${detail.session.last_sequence}:${detail.session.status}:${detail.session.updated_at}`} sessionId={detail.session.id} />}
      <HistoryChart samples={detail.preview} field="heart_rate_bpm" title="Herzfrequenzverlauf" unit="bpm" />
      <HistoryChart samples={detail.preview} field="power_w" title="Leistungsverlauf" unit="W" />
      <HistoryChart samples={detail.preview} field="cadence_rpm" title="Trittfrequenzverlauf" unit="U/min" />
      <HistoryChart samples={detail.preview} field="virtual_speed_mps" title="Virtueller Geschwindigkeitsverlauf" unit="km/h" scale={3.6} />
    </section>}
  </section>
}
