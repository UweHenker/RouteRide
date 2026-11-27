import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LIVE_TIMEOUT_MS, parseLiveFrame, RECONNECT_MS, subscribeLive } from '../src/api/live'
import { readySession } from './trainingFixture'

class FakeSocket {
  static instances: FakeSocket[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  close = vi.fn()
  constructor(public url: URL) { FakeSocket.instances.push(this) }
  frame(sequence = 1, session = readySession) {
    this.onmessage?.({ data: JSON.stringify({ version: 1, type: 'session', sequence, session }) })
  }
}
beforeEach(() => {
  vi.useFakeTimers(); FakeSocket.instances = []; vi.stubGlobal('WebSocket', FakeSocket)
})
afterEach(() => { vi.useRealTimers() })

describe('read-only live transport', () => {
  it.each([null, '{}', 'not-json', JSON.stringify({ version: 2 }),
    JSON.stringify({ version: 1, type: 'session', sequence: 1, session: { ...readySession, power_w: -1 } }),
    JSON.stringify({ version: 1, type: 'session', sequence: 0, session: null }),
    'x'.repeat(128001),
  ])('rejects invalid or incompatible frames', data => {
    expect(() => parseLiveFrame(data)).toThrow()
  })
  it('accepts null and unknown values while preserving zero watts', () => {
    const frame = { version: 1, type: 'session', sequence: 1, session: null }
    expect(parseLiveFrame(JSON.stringify(frame)).session).toBeNull()
    expect(parseLiveFrame(JSON.stringify({ ...frame,
      session: { ...readySession, power_w: 0, cadence_rpm: null } })).session?.power_w).toBe(0)
  })
  it('uses the same origin and only reports connected after a valid frame', () => {
    const state = vi.fn(), stale = vi.fn()
    const stop = subscribeLive(state, stale)
    expect(FakeSocket.instances[0].url.pathname).toBe('/api/v1/live')
    expect(FakeSocket.instances[0].url.host).toBe(window.location.host)
    expect(state).not.toHaveBeenCalled()
    FakeSocket.instances[0].frame()
    expect(state).toHaveBeenCalledWith(readySession)
    expect(stale).not.toHaveBeenCalled()
    stop()
    expect(FakeSocket.instances[0].close).toHaveBeenCalled()
  })
  it('expires a silent connection, reconnects once and drops callbacks from the old socket', async () => {
    const state = vi.fn(), stale = vi.fn()
    const stop = subscribeLive(state, stale)
    const old = FakeSocket.instances[0]
    const late = old.onmessage
    await vi.advanceTimersByTimeAsync(LIVE_TIMEOUT_MS)
    expect(stale).toHaveBeenCalledTimes(1)
    expect(old.close).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(RECONNECT_MS)
    expect(FakeSocket.instances).toHaveLength(2)
    late?.({ data: JSON.stringify({ version: 1, type: 'session', sequence: 1, session: readySession }) })
    expect(state).not.toHaveBeenCalled()
    FakeSocket.instances[1].frame()
    expect(state).toHaveBeenCalledTimes(1)
    stop()
    await vi.advanceTimersByTimeAsync(20000)
    expect(FakeSocket.instances).toHaveLength(2)
  })
  it('rejects nonincreasing sequences, invalid JSON and prevents duplicate retry timers', async () => {
    const stop = subscribeLive(vi.fn(), vi.fn())
    FakeSocket.instances[0].frame(2)
    FakeSocket.instances[0].frame(1)
    FakeSocket.instances[0].onerror?.()
    await vi.advanceTimersByTimeAsync(RECONNECT_MS)
    expect(FakeSocket.instances).toHaveLength(2)
    FakeSocket.instances[1].onmessage?.({ data: '<not-json>' })
    await vi.advanceTimersByTimeAsync(RECONNECT_MS)
    expect(FakeSocket.instances).toHaveLength(3)
    stop()
  })
  it('retries a constructor failure without sending a command', async () => {
    const constructor = vi.fn(function () { throw new Error('not available') })
    vi.stubGlobal('WebSocket', constructor)
    const stale = vi.fn()
    const stop = subscribeLive(vi.fn(), stale)
    expect(stale).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(RECONNECT_MS)
    expect(constructor).toHaveBeenCalledTimes(2)
    stop()
  })
})
