import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { accessRequest, type AccessStatus } from '../api/access'
import { setCSRF } from '../api/request'
import { AccessContext } from '../features/accessContext'

export default function AccessGate({ children }: { children: ReactNode }) {
  const [access, setAccess] = useState<AccessStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [retry, setRetry] = useState(0)
  const state = useRef<AccessStatus | null>(null)
  const mutation = useRef<AbortController | null>(null)
  const generation = useRef(0)

  const publish = useCallback((value: AccessStatus) => {
    state.current = value; setAccess(value); setCSRF(value.csrf_token)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    let running = false
    async function refresh() {
      if (running || mutation.current || controller.signal.aborted) return
      running = true
      const version = generation.current
      try {
        const current = state.current
        const value = await accessRequest(controller.signal,
          current?.mode === 'lan' && current.can_control ? 'control/renew' : undefined)
        if (!controller.signal.aborted && version === generation.current) { publish(value); setError(null) }
      } catch (failure) {
        if (!controller.signal.aborted && version === generation.current) {
          // No claimed control survives an unreachable/expired authorization check.
          const current = state.current
          if (current) publish({ ...current, can_control: false })
          setError(failure instanceof Error ? failure.message : 'Zugriff nicht erreichbar.')
        }
      } finally { running = false }
    }
    function tick() {
      void refresh().finally(() => { if (!controller.signal.aborted) timer = setTimeout(tick, 15000) })
    }
    function check() { void refresh() }
    function lost() {
      generation.current++
      state.current = null; setAccess(null); setCSRF(null)
      setRetry(value => value + 1)
    }
    tick()
    window.addEventListener('routeride-access-lost', lost)
    window.addEventListener('routeride-control-check', check)
    return () => {
      controller.abort(); clearTimeout(timer)
      window.removeEventListener('routeride-access-lost', lost)
      window.removeEventListener('routeride-control-check', check)
    }
  }, [retry, publish])
  useEffect(() => () => { mutation.current?.abort(); setCSRF(null) }, [])

  async function command(action: 'login' | 'control' | 'control/release' | 'logout') {
    if (mutation.current) return
    const controller = new AbortController()
    mutation.current = controller
    generation.current++
    setBusy(true); setError(null)
    try {
      const result = await accessRequest(controller.signal, action, code)
      if (!controller.signal.aborted) { publish(result); setCode('') }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Zugriff nicht möglich.')
    } finally {
      if (mutation.current === controller) mutation.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  const canControl = access?.can_control === true && !error && !busy
  return <AccessContext.Provider value={{ canControl }}>
    {(access?.mode !== 'local' || error) && <section className="access-panel" aria-labelledby="access-title">
      <h2 id="access-title">Browserzugriff</h2>
      {!access && <p>Zugriff wird geprüft …</p>}
      {access?.mode === 'local' && <p>Lokaler Modus · Steuerung verfügbar</p>}
      {access?.mode === 'lan' && !access.authenticated && <form onSubmit={event => { event.preventDefault(); void command('login') }}>
        <p>Mit dem Zugangscode des RouteRide-Servers anmelden.</p>
        <label htmlFor="access-code">Zugangscode</label>
        <input id="access-code" type="password" autoComplete="current-password" maxLength={256}
          value={code} disabled={busy} onChange={event => setCode(event.target.value)} />
        <button disabled={busy || !code} type="submit">Anmelden</button>
      </form>}
      {access?.mode === 'lan' && access.authenticated && <>
        <p role="status">{canControl ? 'Du steuerst das Training.' : 'Lesemodus – Live-Anzeigen bleiben verfügbar.'}</p>
        <div className="actions">
          {access.can_control
            ? <button disabled={busy} onClick={() => { void command('control/release') }}>Steuerung freigeben</button>
            : <button disabled={busy || access.controller_present} onClick={() => { void command('control') }}>Steuerung übernehmen</button>}
          <button className="secondary" disabled={busy} onClick={() => { void command('logout') }}>Abmelden</button>
        </div>
        <p className="hint">Ein Browser steuert, weitere lesen mit. Nach Verbindungsverlust die Steuerung ausdrücklich übernehmen.
          Das Training kann im Backend weiterlaufen; eine Übernahme startet keine Fahrt.</p>
      </>}
      {error && <p role="alert" className="error">{error}</p>}
      {error && <button disabled={busy} onClick={() => setRetry(v => v + 1)}>Zugriff erneut prüfen</button>}
    </section>}
    {access?.authenticated && children}
  </AccessContext.Provider>
}
