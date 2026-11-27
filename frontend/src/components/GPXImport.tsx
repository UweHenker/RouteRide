import RouteProfile from './RouteProfile'
import { useEffect, useRef, useState } from 'react'
import { importGPX, MAX_GPX_BYTES, type ImportResult } from '../api/routes'

export default function GPXImport({ onImported, onSelectionChange, trainingActive = false }: {
  onImported?: (file: File, result: ImportResult) => void
  onSelectionChange?: () => void
  trainingActive?: boolean
} = {}) {
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const active = useRef<AbortController | null>(null)

  useEffect(() => () => { active.current?.abort() }, [])

  async function submit() {
    if (!file || active.current) return
    setError(null)
    setResult(null)
    onSelectionChange?.()
    if (file.size > MAX_GPX_BYTES) {
      setError('Die GPX-Datei darf höchstens 20 MiB groß sein.')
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
      <h2 id="import-title">GPX-Datei einlesen</h2>
      <p>Wähle eine GPX-1.1-Datei mit aufgezeichneten Tracks. Maximal 20 MiB.</p>
      <form onSubmit={event => { event.preventDefault(); void submit() }}>
        <label htmlFor="gpx-file">GPX-Datei auswählen</label>
        <input id="gpx-file" type="file" accept=".gpx,application/gpx+xml" disabled={busy}
          onChange={event => {
            setFile(event.target.files?.[0] ?? null)
            onSelectionChange?.()
            setResult(null)
            setError(null)
          }} />
        <button type="submit" disabled={!file || busy}>{busy ? 'Wird eingelesen …' : 'GPX einlesen'}</button>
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
            das Höhenprofil findest Du im GPX-Trainingsbereich.</p>
          <RouteProfile profile={result.profile} />
        </details>
        <p className="hint">Der Import ist geprüft. Die Datei wird in diesem Schritt noch nicht
          dauerhaft gespeichert. Einzelne Segmente können unten mit dem MockTrainer gefahren werden.</p>
      </div>}
    </section>
  )
}
