import { useEffect, useRef, useState } from 'react'
import { apiFetch } from '../api/request'

export default function FITDownload({ sessionId }: { sessionId: string }) {
  const active = useRef<AbortController | null>(null)
  const resource = useRef<{ url: string; timer: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => () => {
    active.current?.abort()
    if (resource.current) {
      window.clearTimeout(resource.current.timer)
      URL.revokeObjectURL(resource.current.url)
    }
  }, [])
  async function download() {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setBusy(true); setError(null)
    try {
      const response = await apiFetch('/api/v1/history/' + sessionId + '/fit', {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(30000)]),
      })
      if (!response.ok) {
        const data = await response.json()
        throw new Error(typeof data?.detail?.message === 'string' ? data.detail.message : 'FIT-Export fehlgeschlagen.')
      }
      if (!response.headers.get('content-type')?.startsWith('application/vnd.ant.fit')) {
        throw new Error('Ungültige FIT-Antwort.')
      }
      const blob = await response.blob()
      if (controller.signal.aborted) return
      if (resource.current) {
        window.clearTimeout(resource.current.timer); URL.revokeObjectURL(resource.current.url)
      }
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url; link.download = 'routeride-' + sessionId + '.fit'
      link.click()
      resource.current = { url, timer: window.setTimeout(() => {
        URL.revokeObjectURL(url); resource.current = null
      }, 1000) }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'FIT-Export fehlgeschlagen.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      if (active.current === controller) active.current = null
    }
  }
  return <>
    <button type="button" disabled={busy} onClick={() => { void download() }}>
      {busy ? 'FIT wird erstellt …' : 'FIT herunterladen'}
    </button>
    {error && <p role="alert">{error}</p>}
  </>
}
