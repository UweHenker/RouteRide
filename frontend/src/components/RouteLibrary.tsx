import { useEffect, useRef, useState } from 'react'
import { deleteRoute, listRoutes, loadRoute, type RouteDetail, type RoutePage } from '../api/library'
import RouteProfile from './RouteProfile'
import { useAccess } from '../features/accessContext'

export default function RouteLibrary({ revision, selectedId, activeId, trainingActive, onChoose, onLoaded, onDeleted }: {
  revision: number; selectedId: string | null; activeId: string | null; trainingActive: boolean
  onChoose: (id: string) => void; onLoaded: (detail: RouteDetail) => void; onDeleted: (id: string) => void
}) {
  const { canControl } = useAccess()
  const [page, setPage] = useState<RoutePage | null>(null)
  const [offset, setOffset] = useState(0)
  const [refresh, setRefresh] = useState(0)
  const [detail, setDetail] = useState<RouteDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [confirm, setConfirm] = useState<{ id: string; name: string } | null>(null)
  const [deleting, setDeleting] = useState(false)
  const mutation = useRef<AbortController | null>(null)

  useEffect(() => () => mutation.current?.abort(), [])
  useEffect(() => {
    const controller = new AbortController()
    listRoutes(offset, controller.signal).then(result => {
      if (!controller.signal.aborted) {
        if (!result.routes.length && offset > 0) setOffset(Math.max(0, offset - 25))
        else { setPage(result); setError(null) }
      }
    }).catch(failure => {
      if (!controller.signal.aborted) { setPage(null); setError(failure instanceof Error ? failure.message : 'Bibliothek nicht erreichbar.') }
    })
    return () => controller.abort()
  }, [revision, offset, refresh])

  useEffect(() => {
    if (!selectedId) return
    const controller = new AbortController()
    loadRoute(selectedId, controller.signal).then(result => {
      if (!controller.signal.aborted) { setDetail(result); setLoadError(null); onLoaded(result) }
    }).catch(failure => {
      if (!controller.signal.aborted) setLoadError(failure instanceof Error ? failure.message : 'Strecke nicht erreichbar.')
    })
    return () => controller.abort()
  }, [selectedId, onLoaded, refresh])

  async function remove() {
    if (!canControl || !confirm || mutation.current) return
    const controller = new AbortController()
    mutation.current = controller
    setDeleting(true); setError(null)
    try {
      await deleteRoute(confirm.id, controller.signal)
      if (!controller.signal.aborted) {
        onDeleted(confirm.id); setConfirm(null); setRefresh(v => v + 1)
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Löschen fehlgeschlagen.')
    } finally {
      if (!controller.signal.aborted) setDeleting(false)
      if (mutation.current === controller) mutation.current = null
    }
  }

  return <section aria-labelledby="library-title" className="route-library">
    <p className="eyebrow">Auf diesem Rechner gespeichert</p>
    <h2 id="library-title">Streckenbibliothek</h2>
    <p>Gespeicherte Strecken lassen sich nach einem Neustart ohne erneuten Datei-Upload auswählen.</p>
    <button className="secondary" disabled={deleting} onClick={() => { setPage(null); setRefresh(v => v + 1) }}>Bibliothek aktualisieren</button>
    {error && <p role="alert" className="error">{error}</p>}
    {!page && !error && <p>Bibliothek wird geladen …</p>}
    {page && <>
      {!page.routes.length && <p>Noch keine Strecken gespeichert. GPX-/FIT-Datei einlesen und in der Bibliothek speichern.</p>}
      <ul className="library-list">
        {page.routes.map(route => <li key={route.id}>
          <div><strong>{route.name}</strong>
            <p>{(route.distance_m / 1000).toLocaleString('de-DE', { minimumFractionDigits: 3, maximumFractionDigits: 3 })} km
              {' · ' + route.segment_count + ' Segmente · ' + route.point_count + ' Punkte'}</p>
          </div>
          <div className="actions">
            <button disabled={deleting} aria-label={'Strecke auswählen: ' + route.name}
              onClick={() => { setDetail(null); setLoadError(null); onChoose(route.id); setRefresh(v => v + 1) }}>Auswählen</button>
            <button className="danger" disabled={!canControl || deleting || activeId === route.id}
              aria-label={'Strecke löschen: ' + route.name}
              onClick={() => setConfirm({ id: route.id, name: route.name })}>Löschen</button>
          </div>
          {activeId === route.id && <p className="hint">Wird im Training verwendet. Vor dem Löschen das Training beenden.</p>}
        </li>)}
      </ul>
      <div className="actions" aria-label="Bibliotheksseiten">
        <button disabled={offset === 0 || deleting} onClick={() => { setPage(null); setOffset(Math.max(0, offset - 25)) }}>Vorherige Seite</button>
        <button disabled={page.next_offset === null || deleting}
          onClick={() => { setPage(null); setOffset(page.next_offset!) }}>Nächste Seite</button>
      </div>
    </>}
    {confirm && <div role="group" aria-label="Löschen bestätigen">
      <p>Strecke „{confirm.name}“ wirklich dauerhaft aus der Bibliothek löschen?</p>
      <button className="danger" disabled={!canControl || deleting || activeId === confirm.id} onClick={() => { void remove() }}>Endgültig löschen</button>
      <button disabled={deleting} onClick={() => setConfirm(null)}>Abbrechen</button>
    </div>}
    {loadError && selectedId && <p role="alert" className="error">{loadError}</p>}
    {selectedId && detail?.route.id !== selectedId && !loadError && <p>Ausgewählte Strecke wird geladen …</p>}
    {selectedId && detail?.route.id === selectedId && <div>
      <h3>Ausgewählt: {detail.route.name}</h3>
      {!!detail.warnings.length && <ul aria-label="Bibliothekshinweise">{detail.warnings.map((w, i) => <li key={i}>{w.message} ({w.count})</li>)}</ul>}
      <details open={!trainingActive}>
        <summary>Bibliotheksvorschau (manuell)</summary>
        <RouteProfile profile={detail.profile} />
      </details>
    </div>}
  </section>
}
