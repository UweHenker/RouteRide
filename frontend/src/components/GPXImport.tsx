import RouteProfile from './RouteProfile'
import { useAccess } from '../features/accessContext'
import { useEffect, useRef, useState } from 'react'
import { importGPX, MAX_GPX_BYTES, type ImportResult } from '../api/routes'
import { saveRoute } from '../api/library'

export default function GPXImport({ onImported, onSelectionChange, onSaved, trainingActive = false, autoImport = false }: {
  onImported?: (file: File, result: ImportResult) => void
  onSelectionChange?: () => void
  trainingActive?: boolean
  autoImport?: boolean
  onSaved?: () => void
} = {}) {
  const { canControl } = useAccess()
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState<string | null>(null)
  const savingRequest = useRef<AbortController | null>(null)
  const active = useRef<AbortController | null>(null)

  useEffect(() => () => { active.current?.abort(); savingRequest.current?.abort() }, [])

  async function save() {
    if (!canControl || !file || !result || savingRequest.current) return
    const controller = new AbortController()
    savingRequest.current = controller
    setSaving(true); setError(null)
    try {
      const response = await saveRoute(file, controller.signal)
      if (!controller.signal.aborted) {
        setSaved(response.created ? 'Strecke in der Bibliothek gespeichert.' : 'Diese Datei ist bereits in der Bibliothek gespeichert.')
        onSaved?.()
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Speichern fehlgeschlagen.')
    } finally {
      if (!controller.signal.aborted) setSaving(false)
      if (savingRequest.current === controller) savingRequest.current = null
    }
  }

  async function submit(file: File | null) {
    if (!canControl || !file || active.current) return
    setError(null)
    setResult(null)
    setSaved(null)
    onSelectionChange?.()
    if (file.size > MAX_GPX_BYTES) {
      setError('Die Streckendatei darf höchstens 20 MiB groß sein.')
      return
    }
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    try {
      const imported = await importGPX(file, controller.signal)
      if (!controller.signal.aborted) {
        setResult(imported)
        onImported?.(file, imported)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : 'Import fehlgeschlagen.')
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      if (active.current === controller) active.current = null
    }
  }

  return (
    <section aria-labelledby="import-title" className="gpx-import">
      <p className="eyebrow">Deine Strecke</p>
      <h2 id="import-title">GPX-/FIT-Datei einlesen</h2>
      {trainingActive && <p>Die aktuelle Trainingsstrecke bleibt unverändert. Ein anderes Training kann erst nach Beenden vorbereitet werden.</p>}
      <p>Wähle GPX 1.1 oder eine FIT-Aktivität/-Strecke mit GPS-Punkten. Maximal 20 MiB.</p>
      <form onSubmit={event => { event.preventDefault(); void submit(file) }}>
        <label htmlFor="gpx-file">GPX-/FIT-Datei auswählen</label>
        <input id="gpx-file" type="file" accept=".gpx,.fit,application/gpx+xml,application/vnd.ant.fit" disabled={!canControl || busy || saving}
          onChange={event => {
            const selected = event.target.files?.[0] ?? null
            setFile(selected)
            if (autoImport && selected) { void submit(selected); return }
            onSelectionChange?.()
            setResult(null)
            setError(null)
            setSaved(null)
          }} />
        {autoImport ? (busy && <span role="status">Wird eingelesen …</span>) :
          <button type="submit" disabled={!canControl || !file || busy || saving}>{busy ? 'Wird eingelesen …' : 'Datei einlesen'}</button>}
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      {result && <div className="import-result" role="status">
        <h3>{result.name}</h3>
        <p>Datei erfolgreich eingelesen.</p>
        <dl>
          <div><dt>Tracks</dt><dd>{result.track_count}</dd></div>
          <div><dt>Segmente</dt><dd>{result.segment_count}</dd></div>
          <div><dt>Trackpunkte</dt><dd>{result.point_count}</dd></div>
        </dl>
        {result.warnings.length > 0 && <ul aria-label="Importhinweise">
          {result.warnings.map((warning, index) =>
            <li key={index}>{warning.message} ({warning.count})</li>)}
        </ul>}
        <details className="import-preview" open={!trainingActive}>
          <summary>Importvorschau (manuell)</summary>
          <p className="hint">Diese Vorschau dient der Punktauswahl. Die mitlaufende Karte und
            das Höhenprofil findest Du im Trainingsbereich.</p>
          <RouteProfile profile={result.profile} />
        </details>
        <button disabled={!canControl || saving || saved !== null} onClick={() => { void save() }}>
          {saving ? 'Wird gespeichert …' : 'In Bibliothek speichern'}</button>
        {saved && <p>{saved}</p>}
        <p className="hint">Erst „In Bibliothek speichern“ legt die Strecke dauerhaft auf diesem Rechner ab.
          Einzelne Segmente können unten mit dem MockTrainer gefahren werden.</p>
      </div>}
    </section>
  )
}
