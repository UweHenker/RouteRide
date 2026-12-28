import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import useWakeLock from '../src/features/useWakeLock'
import { validSession } from '../src/api/sessions'
import { runningSession } from './trainingFixture'

class Sentinel extends EventTarget {
  release = vi.fn(async () => { this.dispatchEvent(new Event('release')) })
}
function browser(request: unknown) {
  Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: request ? { request } : undefined })
}
let visibility: DocumentVisibilityState = 'visible'
const show = (state: DocumentVisibilityState) => act(async () => {
  visibility = state
  document.dispatchEvent(new Event('visibilitychange'))
})
vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility)
afterEach(() => { visibility = 'visible'; Reflect.deleteProperty(navigator, 'wakeLock') })

describe('screen wake lock (#261)', () => {
  it('holds the lock during the ride and releases it at the end', async () => {
    const sentinel = new Sentinel()
    const request = vi.fn(async () => sentinel)
    browser(request)
    const { result, rerender } = renderHook(({ on }) => useWakeLock(on), { initialProps: { on: false } })
    expect(result.current).toBe('off')
    expect(request).not.toHaveBeenCalled()
    rerender({ on: true })
    await waitFor(() => expect(result.current).toBe('active'))
    rerender({ on: true })
    expect(request).toHaveBeenCalledTimes(1)
    rerender({ on: false })
    expect(sentinel.release).toHaveBeenCalledTimes(1)
    expect(result.current).toBe('off')
  })
  it('asks again when the page becomes visible after the browser dropped the lock', async () => {
    const sentinels = [new Sentinel(), new Sentinel()]
    const request = vi.fn(async () => sentinels[request.mock.calls.length - 1])
    browser(request)
    const { result } = renderHook(() => useWakeLock(true))
    await waitFor(() => expect(result.current).toBe('active'))
    await show('hidden')
    await act(async () => { sentinels[0].dispatchEvent(new Event('release')) })
    expect(result.current).toBe('waiting')
    await show('visible')
    await waitFor(() => expect(result.current).toBe('active'))
    expect(request).toHaveBeenCalledTimes(2)
  })
  it('reports a missing or refused lock', async () => {
    browser(null)
    const missing = renderHook(() => useWakeLock(true))
    await waitFor(() => expect(missing.result.current).toBe('unavailable'))
    browser(vi.fn(async () => { throw new DOMException('refused', 'NotAllowedError') }))
    const refused = renderHook(() => useWakeLock(true))
    await waitFor(() => expect(refused.result.current).toBe('unavailable'))
  })
  it('releases a lock that arrives after the ride has ended', async () => {
    const sentinel = new Sentinel()
    let grant: ((value: Sentinel) => void) | undefined
    browser(vi.fn(() => new Promise<Sentinel>(resolve => { grant = resolve })))
    const { unmount } = renderHook(() => useWakeLock(true))
    unmount()
    await act(async () => { grant?.(sentinel) })
    expect(sentinel.release).toHaveBeenCalledTimes(1)
  })
  it('accepts only known states of the backend', () => {
    expect(validSession({ ...runningSession, keep_awake: 'failed' })).toBe(true)
    expect(validSession({ ...runningSession, keep_awake: 'yes' })).toBe(false)
  })
})
