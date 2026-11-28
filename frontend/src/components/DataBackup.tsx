import { useEffect, useRef, useState } from 'react'
import { createBackup, downloadBackup, inspectBackup, recoveryBackup, restoreBackup, type BackupPreview } from '../api/backups'
export default function DataBackup({ sessionId, disabled, onBusy, onRestored }: {
  sessionId: string | null; disabled: boolean; onBusy: (busy: boolean) => void; onRestored: () => void
}) {
  const [file, setFile] = useState<File | null>(null), [preview, setPreview] = useState<BackupPreview | null>(null)
  const [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null), [notice, setNotice] = useState<string | null>(null)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => { active.current?.abort() }, [])
  async function run(operation: (signal: AbortSignal) => Promise<void>) {
    if (disabled || active.current) return
    const controller = new AbortController(); active.current = controller
    setBusy(true); onBusy(true); setError(null); setNotice(null)
    try { await operation(controller.signal) }
    catch (e) { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Datensicherung fehlgeschlagen.') }
    finally { if (!controller.signal.aborted) { setBusy(false); onBusy(false) }; if (active.current === controller) active.current = null }
  }
  return <section aria-label="Datensicherung"><h3>Datensicherung und Wiederherstellung</h3>
    <p>Sichert alle Strecken, Einstellungen und Trainingsdaten gemeinsam. Vorher das Training beenden; auch vorbereitete oder pausierte Fahrten sind gesperrt.</p>
    <p>Die Datei enthält persönliche Strecken und Messwerte und ist unverschlüsselt. Bewahre sie geschützt auf. Es findet kein automatischer Upload statt.</p>
    {disabled && <p>Datensicherung erfordert einen aktuellen Trainingszustand, Steuerrechte und eine beendete Fahrt.</p>}
    <fieldset disabled={disabled || busy} className="control-fieldset"><legend>Gesamten Datenbestand sichern</legend>
      <button onClick={() => { void run(async signal => { const blob = await createBackup(sessionId, signal); if (!signal.aborted) { downloadBackup(blob); setNotice('Sicherung zum Speichern heruntergeladen.') } }) }}>Datensicherung herunterladen</button>
      <button onClick={() => { void run(async signal => { const blob = await recoveryBackup(signal); if (!signal.aborted) downloadBackup(blob, 'routeride-vor-wiederherstellung') }) }}>Stand vor letzter Wiederherstellung herunterladen</button>
    </fieldset>
    <fieldset disabled={disabled || busy} className="control-fieldset"><legend>Sicherung wiederherstellen</legend>
      <label>Sicherungsdatei auswählen<input type="file" accept=".sqlite3" onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null); setConfirmed(false); setError(null); setNotice(null) }} /></label>
      <button disabled={!file} onClick={() => { if (file) { setPreview(null); setConfirmed(false); void run(async signal => { const data = await inspectBackup(file, signal); if (!signal.aborted) setPreview(data) }) } }}>Sicherung prüfen</button>
      {preview && <><p>Geprüfte Sicherung: {preview.routes} Strecken · {preview.sessions} Trainings · {preview.samples} Messwerte · Schema {preview.schema_version}.</p>
        <p>Die Wiederherstellung ersetzt den gesamten aktuellen Datenbestand. Der vorherige Stand wird automatisch gesichert und kann anschließend heruntergeladen werden. Keine Fahrt wird wieder gestartet. Die Ansicht lädt danach neu.</p>
        <label><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />Ich möchte den aktuellen Datenbestand vollständig ersetzen.</label>
        <button disabled={!confirmed || !file} onClick={() => { if (file && confirmed) void run(async signal => { await restoreBackup(file, preview, sessionId, signal); if (!signal.aborted) onRestored() }) }}>Datenbestand jetzt ersetzen</button>
      </>}
    </fieldset>
    {busy && <p role="status">Datensicherung wird verarbeitet. Bitte das Fenster geöffnet lassen.</p>}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
  </section>
}
