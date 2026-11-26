import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App'

describe('backend connection', () => {
  it('shows loading until the request completes', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    render(<App />)
    expect(screen.getByRole('status')).toHaveTextContent('Backend wird geprüft')
    expect(screen.getByRole('button')).toBeDisabled()
  })

  it('shows a successful health response', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'ok' }) })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    expect(await screen.findByText('Backend erreichbar')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/health', { signal: expect.any(AbortSignal) })
  })

  it.each([
    ['network', () => Promise.reject(new Error('offline'))],
    ['HTTP', () => Promise.resolve({ ok: false })],
    ['contract', () => Promise.resolve({ ok: true, json: async () => ({ status: 'bad' }) })],
    ['JSON', () => Promise.resolve({ ok: true, json: async () => { throw new Error('invalid') } })],
  ])('handles %s failure and permits retry', async (_name, firstResponse) => {
    const fetchMock = vi.fn().mockImplementationOnce(firstResponse)
      .mockResolvedValue({ ok: true, json: async () => ({ status: 'ok' }) })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    expect(await screen.findByText(/Backend nicht erreichbar/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Erneut prüfen' }))
    expect(await screen.findByText('Backend erreichbar')).toBeInTheDocument()
  })

  it('reports an unresponsive backend after five seconds', async () => {
    vi.useFakeTimers()
    try {
      vi.stubGlobal('fetch', vi.fn<typeof fetch>((_url, init) => new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
      })))
      render(<App />)
      await act(async () => { await vi.advanceTimersByTimeAsync(5000) })
      expect(screen.getByRole('status')).toHaveTextContent('Backend nicht erreichbar')
      expect(screen.getByRole('button')).toBeEnabled()
    } finally {
      vi.useRealTimers()
    }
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
