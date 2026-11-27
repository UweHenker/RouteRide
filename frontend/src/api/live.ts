import { validSession, type TrainingSession } from './sessions'

export const LIVE_TIMEOUT_MS = 5000
export const RECONNECT_MS = 2000

export interface LiveFrame {
  version: 1; type: 'session'; sequence: number; session: TrainingSession | null
}
export function parseLiveFrame(data: unknown): LiveFrame {
  if (typeof data !== 'string' || data.length > 128000) throw new Error('Invalid live frame')
  const v: unknown = JSON.parse(data)
  if (typeof v !== 'object' || v === null) throw new Error('Invalid live frame')
  const frame = v as Record<string, unknown>
  if (frame.version !== 1 || frame.type !== 'session'
    || typeof frame.sequence !== 'number' || !Number.isSafeInteger(frame.sequence) || frame.sequence < 1
    || !(frame.session === null || validSession(frame.session))) throw new Error('Invalid live frame')
  return frame as unknown as LiveFrame
}

export function subscribeLive(onSession: (session: TrainingSession | null) => void,
  onStale: () => void): () => void {
  let stopped = false
  let socket: WebSocket | null = null
  let retry: ReturnType<typeof setTimeout> | undefined
  let watchdog: ReturnType<typeof setTimeout> | undefined
  function connect() {
    if (stopped) return
    let lastSequence = 0
    const url = new URL('/api/v1/live', window.location.href)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    function lost() {
      if (stopped || socket !== connection) return
      clearTimeout(watchdog)
      socket = null
      connection.onclose = null; connection.onerror = null; connection.onmessage = null
      connection.close()
      onStale()
      retry = setTimeout(connect, RECONNECT_MS)
    }
    let connection: WebSocket
    try { connection = new WebSocket(url) } catch {
      onStale(); retry = setTimeout(connect, RECONNECT_MS); return
    }
    socket = connection
    watchdog = setTimeout(lost, LIVE_TIMEOUT_MS)
    connection.onmessage = event => {
      if (stopped || socket !== connection) return
      try {
        const frame = parseLiveFrame(event.data)
        if (frame.sequence <= lastSequence) throw new Error('Out of order frame')
        lastSequence = frame.sequence
        clearTimeout(watchdog)
        watchdog = setTimeout(lost, LIVE_TIMEOUT_MS)
        onSession(frame.session)
      } catch { lost() }
    }
    connection.onclose = lost
    connection.onerror = lost
  }
  connect()
  return () => {
    stopped = true; clearTimeout(retry); clearTimeout(watchdog)
    if (socket) {
      socket.onmessage = null; socket.onclose = null; socket.onerror = null; socket.close()
      socket = null
    }
  }
}
