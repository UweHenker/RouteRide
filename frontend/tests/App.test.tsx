import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App'
import { APPLICATION_EXITED_EVENT, HEALTH_INTERVAL_MS } from '../src/features/backendWatch'

const healthy = () => Promise.resolve({ ok: true, json: async () => ({ status: 'ok' }) })
const offline = () => Promise.reject(new Error('offline'))
const dialogTitle = 'RouteRide-Backend nicht erreichbar'
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe('backend connection (ADR 0041)', () => {
  it('shows no status line, no retry button and no remote link while the backend answers', async () => {
    const fetchMock = vi.fn(healthy)
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    expect(screen.queryByText(/Backend wird geprüft/)).not.toBeInTheDocument()
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/v1/health', { signal: expect.any(AbortSignal) }))
    await vi.waitFor(() => expect(screen.queryByRole('heading', { level: 1, name: 'RouteRide' })).toBeInTheDocument())
    expect(screen.queryByText('Backend erreichbar')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Erneut prüfen' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /iPhone/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Programmversion')).toHaveTextContent('Version')
  })

  it.each([
    ['network', offline],
    ['HTTP', () => Promise.resolve({ ok: false })],
    ['contract', () => Promise.resolve({ ok: true, json: async () => ({ status: 'bad' }) })],
    ['JSON', () => Promise.resolve({ ok: true, json: async () => { throw new Error('invalid') } })],
  ])('asks for a restart on a %s failure at start and reconnects on request', async (_name, firstResponse) => {
    const fetchMock = vi.fn().mockImplementationOnce(firstResponse).mockImplementation(healthy)
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    const dialog = await screen.findByRole('dialog', { name: dialogTitle })
    expect(dialog).toHaveTextContent('über das Startmenü öffnen')
    fireEvent.click(screen.getByRole('button', { name: 'Erneut verbinden' }))
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('keeps a small notice after the dialog is closed', async () => {
    vi.stubGlobal('fetch', vi.fn(offline))
    render(<App />)
    await screen.findByRole('dialog', { name: dialogTitle })
    fireEvent.click(screen.getByRole('button', { name: `${dialogTitle} schließen` }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('über das Startmenü neu starten')
    expect(screen.getByRole('button', { name: 'Erneut verbinden' })).toBeEnabled()
  })

  it('reports an unresponsive backend after five seconds', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn<typeof fetch>((_url, init) => new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
    })))
    render(<App />)
    await act(async () => { await vi.advanceTimersByTimeAsync(4900) })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await act(async () => { await vi.advanceTimersByTimeAsync(200) })
    expect(screen.getByRole('dialog', { name: dialogTitle })).toBeInTheDocument()
  })

  it('ignores one missed check during use but reports a longer outage, keeping the workspace', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let up = true
    vi.stubGlobal('fetch', vi.fn(() => up ? healthy() : offline()))
    render(<App />)
    await act(async () => { await vi.advanceTimersByTimeAsync(10) })
    const heading = screen.getByRole('heading', { level: 1, name: 'RouteRide' })
    up = false
    await act(async () => { await vi.advanceTimersByTimeAsync(HEALTH_INTERVAL_MS) })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await act(async () => { await vi.advanceTimersByTimeAsync(HEALTH_INTERVAL_MS) })
    expect(screen.getByRole('dialog', { name: dialogTitle })).toHaveTextContent('nicht automatisch fortgesetzt')
    expect(heading).toBeInTheDocument() // same element: the ride view was not remounted
    up = true
    await act(async () => { await vi.advanceTimersByTimeAsync(HEALTH_INTERVAL_MS) })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('reports nothing after a deliberate exit of the application', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let up = true
    vi.stubGlobal('fetch', vi.fn(() => up ? healthy() : offline()))
    render(<App />)
    await act(async () => { await vi.advanceTimersByTimeAsync(10) })
    act(() => { window.dispatchEvent(new Event(APPLICATION_EXITED_EVENT)) })
    up = false
    await act(async () => { await vi.advanceTimersByTimeAsync(3 * HEALTH_INTERVAL_MS) })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByText(/über das Startmenü/)).not.toBeInTheDocument()
  })

  it('aborts a request on unmount', () => {
    const fetchMock = vi.fn<typeof fetch>(() => new Promise<Response>(() => {}))
    vi.stubGlobal('fetch', fetchMock)
    const { unmount } = render(<App />)
    const signal = fetchMock.mock.calls[0][1]?.signal
    unmount()
    expect(signal?.aborted).toBe(true)
  })
})
