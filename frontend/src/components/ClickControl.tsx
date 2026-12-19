import { useCallback, useEffect, useRef, useState } from 'react'
import { connectClick, disconnectClick, getClick, type ClickState } from '../api/click'

const POLL_MS = 3000
const labels: Record<ClickState['status'], string> = {
  not_integrated: 'Bluetooth nicht aktiviert',
  disconnected: 'Nicht verbunden',
  connecting: 'Wird verbunden …',
  connected: 'Verbunden',
  incompatible: 'Nicht kompatibel',
  lost: 'Verbindung verloren',
}

/** Zwift Click as the only manual gear input (ADR 0022, ADR 0041); without it only the automatic shifts.
 * With autoConnect the Click is searched and connected once when RouteRide starts. */
export default function ClickControl({ autoConnect = false, compact = false }: { autoConnect?: boolean; compact?: boolean }) {
  const tried = useRef(false)
  const [state, setState] = useState<ClickState | null>(null)
  // Error of an explicit action (connect/disconnect): stays until the next action.
  const [error, setError] = useState<string | null>(null)
  // #169: error of the periodic status query; the next valid status clears it.
  const [pollError, setPollError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      const next = await getClick(signal)
      setState(next)
      setPollError(null)
      return next
    } catch (e) {
      if (!signal?.aborted) setPollError(e instanceof Error ? e.message : 'Zwift-Click-Zustand nicht erreichbar.')
      return null
    }
  }, [])

  const run = useCallback(async (action: () => Promise<ClickState>) => {
    setBusy(true); setError(null)
    try { setState(await action()) } catch (e) {
      setError(e instanceof Error ? e.message : 'Aktion fehlgeschlagen.')
      await refresh()
    } finally { setBusy(false) }
  }, [refresh])

  useEffect(() => {
    const controller = new AbortController()
    const first = window.setTimeout(() => {
      void refresh(controller.signal).then(current => {
        if (autoConnect && !tried.current && current?.status === 'disconnected' && !controller.signal.aborted) {
          tried.current = true
          void run(connectClick)
        }
      })
    }, 0)
    const timer = window.setInterval(() => { void refresh(controller.signal) }, POLL_MS)
    return () => { controller.abort(); window.clearTimeout(first); window.clearInterval(timer) }
  }, [refresh, autoConnect, run])

  if (!state || state.status === 'not_integrated') return null
  const message = error ?? pollError
  const connected = state.status === 'connected'
  const parts = connected ? ` · ${state.parts === 1 ? '1 Teil' : `${state.parts} Teile`}` : ''
  const battery = connected && state.battery_pct !== null ? ` · Batterie ${state.battery_pct} %` : ''
  // ADR 0034: a lone part often sends no keys; RouteRide keeps looking for the other one.
  const onePart = connected && state.parts === 1
  const onePartHint = onePart && <p className="hint click-one-part">
    Nur ein Teil verbunden: Die Tasten kommen dann oft nicht an. Drücke kurz eine Taste an jedem Teil, RouteRide verbindet den zweiten Teil automatisch.</p>
  // Compact: one status line on the main screen; a button only when the Click needs connecting.
  if (compact) return <section className="click-control click-compact" aria-label="Zwift Click">
    <p role="status">Zwift Click: {labels[state.status]}{parts}{battery}</p>
    {onePartHint}
    {!connected && <button disabled={busy || state.status === 'connecting'} onClick={() => { void run(connectClick) }}>
      {state.status === 'lost' ? 'Zwift Click erneut verbinden' : 'Zwift Click verbinden'}</button>}
    {message && <p role="alert" className="error">{message}</p>}
  </section>
  return <section className="click-control" aria-label="Zwift Click">
    <h4>Zwift Click</h4>
    <p role="status">{labels[state.status]}{parts}{battery}</p>
    {onePartHint}
    {connected
      ? <button disabled={busy} onClick={() => { void run(disconnectClick) }}>Zwift Click trennen</button>
      : <button disabled={busy || state.status === 'connecting'} onClick={() => { void run(connectClick) }}>
        {state.status === 'lost' ? 'Zwift Click erneut verbinden' : 'Zwift Click verbinden'}</button>}
    <p className="hint">{connected
      ? '„+“ schaltet einen Gang schwerer, „−“ einen leichter. Nach 10 s übernimmt wieder die Automatik.'
      : 'Vor dem Verbinden eine Taste am Click drücken. Die Suche dauert etwa 8 Sekunden. Ohne Click schaltet nur die Automatik.'}</p>
    {message && <p role="alert" className="error">{message}</p>}
  </section>
}
