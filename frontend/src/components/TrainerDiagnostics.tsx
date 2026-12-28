import { useEffect, useState } from 'react'
import { downloadDiagnostics, getDiagnostics, type TrainerDiagnostics as Report } from '../api/diagnostics'
import { controlsGearLoad, trainerLabels } from '../api/trainers'
import { trainerPreparationMessage } from '../features/trainerPreparation'
const stateLabels: Record<string, string> = { disconnected: 'Getrennt', connecting: 'Verbindet', ready: 'Bereit', running: 'Training läuft', paused: 'Pausiert', finished: 'Beendet', fault: 'Fehler' }
export default function TrainerDiagnostics() {
  const [report, setReport] = useState<Report | null>(null), [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(true), [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    getDiagnostics(controller.signal).then(data => { if (!controller.signal.aborted) setReport(data) })
      .catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Diagnose fehlgeschlagen.') })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [revision])
  const t = report?.trainer
  const value = (v: number | null, unit: string) => v === null ? 'Unbekannt' : v.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' ' + unit
  return <section aria-label="Trainerdiagnose"><h3>Trainerdiagnose</h3>
    <p>Momentaufnahme beim Öffnen oder Aktualisieren. Die Diagnose löst keine Suche oder Verbindung aus.</p>
    <button disabled={busy} onClick={() => { setBusy(true); setError(null); setReport(null); setRevision(n => n + 1) }}>Diagnose aktualisieren</button>
    <button disabled={busy || !report} onClick={() => { if (report) downloadDiagnostics(report) }}>Diagnosebericht herunterladen</button>
    {busy && <p role="status">Diagnose wird geladen …</p>}{error && <p role="alert">{error}</p>}
    {report && <><p>Stand: {new Date(report.created_at).toLocaleString('de-DE')} · Bluetooth-Suche {report.bluetooth_enabled ? 'aktiviert' : 'nicht aktiviert'}.</p>
      {!t ? <p>Noch kein Trainer vorbereitet. Strecke wählen und Training vorbereiten; anschließend Diagnose aktualisieren.</p> : <>
        <dl className="training-metrics"><div><dt>Trainerquelle</dt><dd>{trainerLabels[t.source]}</dd></div>
          <div><dt>Verbindung</dt><dd>{t.connected ? 'Verbunden' : 'Getrennt'} · {stateLabels[t.state] ?? t.state}</dd></div>
          {t.bluetooth_os_error != null && <div><dt>Bluetooth-Fehlercode des Betriebssystems</dt><dd>{t.bluetooth_os_error}</dd></div>}
          <div><dt>Datenzustand</dt><dd>{t.fresh ? 'Frische Messwerte' : t.sample_age_s === null ? 'Noch keine Messwerte' : 'Keine aktuellen Messwerte'}</dd></div>
          <div><dt>Messwertalter bei Abruf</dt><dd>{value(t.sample_age_s, 's')}</dd></div>
          <div><dt>Leistung</dt><dd>{value(t.power_w, 'W')}</dd></div><div><dt>Kadenz</dt><dd>{value(t.cadence_rpm, 'U/min')}</dd></div>
          <div><dt>Trainer-Geschwindigkeit</dt><dd>{value(t.trainer_speed_mps === null ? null : t.trainer_speed_mps * 3.6, 'km/h')}</dd></div>
          <div><dt>Herzfrequenz</dt><dd>{value(t.heart_rate_bpm ?? null, 'bpm')}</dd></div>
          {t.power_range && <div><dt>Gemeldeter Leistungsbereich</dt><dd>{t.power_range.minimum_w}–{t.power_range.maximum_w} W · Raster {t.power_range.increment_w} W</dd></div>}
          <div><dt>App-Modus</dt><dd>{t.capabilities ? t.capabilities.telemetry_only ? 'Nur Messwerte' : controlsGearLoad(t.source) ? 'Gangabhängige FTMS-Leistungssteuerung' : t.source === 'ble_simulation' ? 'FTMS-Streckenlast' : 'Mock-Simulation' : 'Noch nicht ermittelt'}</dd></div>
        </dl>
        <p>{trainerPreparationMessage(t.reason, t.source) ?? (t.reason === 'missing_power' ? 'Leistung fehlt. Verbindung und Trainer prüfen, danach ausdrücklich fortsetzen.'
          : ['connection_lost', 'telemetry_lost'].includes(t.reason) ? 'Verbindung oder Datenempfang fehlgeschlagen. ' + (t.source === 'wifi_gear' ? 'WLAN von Trainer und PC' : 'Bluetooth, Berechtigung') + ' und andere Trainer-Apps prüfen; danach eine neue Fahrt vorbereiten.'
          : t.state === 'fault' ? 'Training wurde wegen eines Fehlers angehalten. Neue Fahrt ausdrücklich vorbereiten.'
          : 'Bei fehlenden Werten den Trainer bewegen und die Diagnose erneut aktualisieren. Es gibt keine automatische Wiederaufnahme.')}</p>
        <p>Statuscode: {t.reason} · Messwertgrenze: {value(t.sample_timeout_s, 's')}.</p>
        <p>Gemeldete FTMS-Fähigkeiten: {t.reported_features ? `Machine 0x${t.reported_features.machine_bits.toString(16).padStart(8, '0')} · Target 0x${t.reported_features.target_bits.toString(16).padStart(8, '0')}` : 'Nicht verfügbar (keine FTMS-Featuremeldung).'} Gemeldete Bits sind keine Freigabe zur Steuerung.</p>
        <p>Reale Trainer- und Cog-Kompatibilität ist noch nicht geprüft.</p>
      </>}
      {report.trace && <p>Der Download enthält das Ablaufprotokoll seit Programmstart mit {report.trace.events.length} Einträgen.
        {report.trace.discarded > 0 && ` Ältere Einträge verworfen: ${report.trace.discarded}.`}</p>}
      {report.trace?.log_file && <p className="log-file">Logdatei dieser Sitzung: %LOCALAPPDATA%\RouteRide\logs\{report.trace.log_file}
        {report.trace.log_file_error && ` – Schreiben gestoppt (${report.trace.log_file_error}).`}</p>}
      <p>Der Bericht enthält technische Werte und Bedienaktionen. Strecken, GPS, Geräteadressen und Zugangsdaten sind nicht enthalten.</p>
    </>}
  </section>
}
