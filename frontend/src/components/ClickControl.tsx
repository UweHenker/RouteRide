import { useCallback, useEffect, useRef, useState } from 'react'
import { connectClick, disconnectClick, getClick, setMinusRefresh, type ClickState } from '../api/click'

const POLL_MS = 3000
// ADR 0047: the rider's choice for the restart of the "−" part survives a RouteRide restart.
export const MINUS_REFRESH_KEY = 'routeride.click.minusRefresh'

function storedMinusRefresh(): boolean | null {
  try {
    const value = window.localStorage.getItem(MINUS_REFRESH_KEY)
    return value === 'true' ? true : value === 'false' ? false : null
  } catch { return null }
}

function storeMinusRefresh(enabled: boolean) {
  try { window.localStorage.setItem(MINUS_REFRESH_KEY, String(enabled)) } catch { /* not persisted */ }
}
const labels: Record<ClickState['status'], string> = {
  not_integrated: 'Bluetooth nicht aktiviert',
  disconnected: 'Nicht verbunden',
  connecting: 'Wird verbunden …',
  connected: 'Verbunden',
  incompatible: 'Nicht kompatibel',
  lost: 'Verbindung verloren',
}

// Short pill texts for the server's connect errors (the full message stays in the tooltip and the alert).
const shortErrors: [RegExp, string][] = [
  [/^Kein Zwift Click gefunden/, 'Nicht gefunden'],
  [/nicht unterstützt/, 'Nicht kompatibel'],
]
const shortError = (message: string) => shortErrors.find(([pattern]) => pattern.test(message))?.[1] ?? 'Fehler'
const pillTones: Record<ClickState['status'], 'ok' | 'warn' | 'error' | 'neutral'> = {
  not_integrated: 'neutral', disconnected: 'neutral', connecting: 'warn', connected: 'ok', incompatible: 'error', lost: 'error',
}

/** Zwift Click as the only manual gear input (ADR 0022, ADR 0041); without it only the automatic shifts.
 * With autoConnect the Click is searched and connected once when RouteRide starts.
 * pill: a status chip in the header next to the trainer; a click on it connects when needed. */
export default function ClickControl({ autoConnect = false, compact = false, pill = false }: {
  autoConnect?: boolean; compact?: boolean; pill?: boolean
}) {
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
      void refresh(controller.signal).then(async current => {
        const wanted = storedMinusRefresh()
        if (current && current.status !== 'not_integrated' && wanted !== null
            && wanted !== current.minus_refresh && !controller.signal.aborted) {
          try { setState(await setMinusRefresh(wanted)) } catch (e) {
            setError(e instanceof Error ? e.message : 'Einstellung für den Zwift Click konnte nicht gespeichert werden.')
          }
        }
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
  // #239: header chip like the trainer's; a click connects, the full message is the tooltip.
  if (pill) {
    const canConnect = !connected && state.status !== 'connecting'
    const tone = message ? 'error' : onePart ? 'warn' : pillTones[state.status]
    const value = message ? shortError(message) : state.status === 'connecting' ? 'Verbindet …'
      : `${labels[state.status]}${connected ? (state.parts === 1 ? ' · 1 Teil' : '') + (state.battery_pct !== null ? ` · ${state.battery_pct} %` : '') : ''}`
    const hint = message ?? (onePart ? 'Nur ein Teil verbunden: Drücke kurz eine Taste an jedem Teil.'
      : canConnect ? 'Vor dem Verbinden eine Taste am Click drücken. Ohne Click schaltet nur die Automatik.' : undefined)
    const content = <><span className="chip-dot" aria-hidden="true" /><span className="chip-label">Zwift Click</span> <span className="chip-value">{value}</span></>
    return <ul className="status-chips click-pill" aria-label="Zwift Click">
      <li className={`status-chip tone-${tone}`} title={hint}>
        {canConnect
          ? <button type="button" className="chip-button" disabled={busy} onClick={() => { void run(connectClick) }}
            aria-label={`Zwift Click: ${value}. ${state.status === 'lost' ? 'Zwift Click erneut verbinden' : 'Zwift Click verbinden'}`}>
            {content}<span className="chip-action">{busy ? 'Sucht …' : 'Verbinden'}</span></button>
          : <span role="status" className="chip-content">{content}</span>}
      </li>
      {message && <li className="sr-only" role="alert">{message}</li>}
    </ul>
  }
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
    <label className="click-minus-refresh">
      <input type="checkbox" checked={state.minus_refresh} disabled={busy}
        onChange={event => { const enabled = event.target.checked; storeMinusRefresh(enabled); void run(() => setMinusRefresh(enabled)) }} />
      „−“-Teil alle 40 s neu starten
    </label>
    <p className="hint">Ohne Neustart funktioniert „−“ nur, wenn die Zwift-App den Click in den letzten 24 Stunden freigeschaltet hat; sonst nach etwa einer Minute nicht mehr. Der Neustart belastet Bluetooth und stand bei einem Fahrtabbruch im Verdacht.</p>
    <p className="hint">{connected
      ? '„+“ schaltet einen Gang schwerer, „−“ einen leichter. Nach 10 s übernimmt wieder die Automatik.'
      : 'Vor dem Verbinden eine Taste am Click drücken. Die Suche dauert etwa 8 Sekunden. Ohne Click schaltet nur die Automatik.'}</p>
    {message && <p role="alert" className="error">{message}</p>}
  </section>
}
