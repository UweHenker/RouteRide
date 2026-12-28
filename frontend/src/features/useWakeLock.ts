import { useEffect, useState } from 'react'

/** 'waiting': requested or page hidden; 'unavailable': the browser has no lock or refused it. */
export type WakeLockStatus = 'off' | 'waiting' | 'active' | 'unavailable'

/** Screen Wake Lock of the browser (#261, ADR 0060), beside the request of the backend to the operating
 * system. The browser drops the lock when the page is hidden, so it is requested again when it returns. */
export default function useWakeLock(wanted: boolean): WakeLockStatus {
  const [status, setStatus] = useState<Exclude<WakeLockStatus, 'off'>>('waiting')
  useEffect(() => {
    if (!wanted) return
    let ended = false
    let pending = false
    let lock: WakeLockSentinel | null = null
    async function request() {
      if (ended || pending || lock || document.visibilityState !== 'visible') return
      pending = true
      try {
        // Missing in older browsers although the type says otherwise.
        const api = navigator.wakeLock as WakeLock | undefined
        if (!api) { setStatus('unavailable'); return }
        const sentinel = await api.request('screen')
        if (ended) { void sentinel.release().catch(() => { /* already released by the browser */ }); return }
        lock = sentinel
        sentinel.addEventListener('release', () => {
          if (lock === sentinel) lock = null
          if (!ended) setStatus('waiting')
        })
        setStatus('active')
      } catch {
        // E.g. battery saver. A hidden page is no failure: the next visibilitychange tries again.
        if (!ended) setStatus(document.visibilityState === 'visible' ? 'unavailable' : 'waiting')
      } finally { pending = false }
    }
    const visible = () => { void request() }
    document.addEventListener('visibilitychange', visible)
    void request()
    return () => {
      ended = true
      document.removeEventListener('visibilitychange', visible)
      void lock?.release().catch(() => { /* already released by the browser */ })
      lock = null
      setStatus('waiting')
    }
  }, [wanted])
  return wanted ? status : 'off'
}
