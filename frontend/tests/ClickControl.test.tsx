import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import ClickControl from '../src/components/ClickControl'

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))
const state = (status: string, extra = {}) => ({ status, parts: 0, battery_pct: null, shifts: 0, minus_refresh: false, ...extra })
afterEach(() => { vi.unstubAllGlobals(); window.localStorage.clear() })

test('connects the Click explicitly and shows parts and battery', async () => {
  const fetch = vi.fn((url: string) => url === '/api/v1/click/connect'
    ? json(state('connected', { parts: 2, battery_pct: 100 }))
    : json(state('disconnected')))
  vi.stubGlobal('fetch', fetch)
  render(<ClickControl />)
  const connect = await screen.findByRole('button', { name: 'Zwift Click verbinden' })
  expect(screen.getByRole('status')).toHaveTextContent('Nicht verbunden')
  fireEvent.click(connect)
  expect(await screen.findByText(/Verbunden · 2 Teile · Batterie 100 %/)).toBeInTheDocument()
  expect(fetch.mock.calls.filter(([url]) => url === '/api/v1/click/connect')).toHaveLength(1)
  expect(screen.getByRole('button', { name: 'Zwift Click trennen' })).toBeInTheDocument()
})

test('shows the server message when no Click is found', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => url === '/api/v1/click/connect'
    ? json({ detail: { code: 'click_not_found', message: 'Kein Zwift Click gefunden.' } }, 409)
    : json(state('disconnected'))))
  render(<ClickControl />)
  fireEvent.click(await screen.findByRole('button', { name: 'Zwift Click verbinden' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Kein Zwift Click gefunden.')
})

test('offers reconnect after a lost connection and hides itself without Bluetooth', async () => {
  vi.stubGlobal('fetch', vi.fn(() => json(state('lost'))))
  const { unmount } = render(<ClickControl />)
  expect(await screen.findByRole('button', { name: 'Zwift Click erneut verbinden' })).toBeInTheDocument()
  unmount()
  vi.stubGlobal('fetch', vi.fn(() => json(state('not_integrated'))))
  const { container } = render(<ClickControl />)
  await vi.waitFor(() => expect(fetch).toBeDefined())
  expect(container).toBeEmptyDOMElement()
})

test('connects automatically once at start when asked to', async () => {
  const fetch = vi.fn((url: string) => url === '/api/v1/click/connect'
    ? json(state('connected', { parts: 2, battery_pct: 90 }))
    : json(state('disconnected')))
  vi.stubGlobal('fetch', fetch)
  render(<ClickControl autoConnect />)
  expect(await screen.findByText(/Verbunden · 2 Teile · Batterie 90 %/)).toBeInTheDocument()
  expect(fetch.mock.calls.filter(([url]) => url === '/api/v1/click/connect')).toHaveLength(1)
})

test('does not connect automatically without autoConnect or when already connected', async () => {
  const fetch = vi.fn((url: string) => json(state(url ? 'connected' : 'lost', { parts: 2 })))
  vi.stubGlobal('fetch', fetch)
  render(<ClickControl autoConnect />)
  await screen.findByText(/Verbunden · 2 Teile/)
  expect(fetch.mock.calls.filter(([url]) => url === '/api/v1/click/connect')).toHaveLength(0)
})

test('compact view shows one status line and offers connecting only when needed', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => json(state(url ? 'connected' : 'lost', { parts: 2, battery_pct: 100 }))))
  const { unmount } = render(<ClickControl compact />)
  expect(await screen.findByRole('status')).toHaveTextContent('Zwift Click: Verbunden · 2 Teile · Batterie 100 %')
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  expect(screen.queryByText(/schaltet einen Gang schwerer/)).not.toBeInTheDocument()
  unmount()
  vi.stubGlobal('fetch', vi.fn((url: string) => json(state(url ? 'disconnected' : 'lost'))))
  render(<ClickControl compact />)
  expect(await screen.findByRole('button', { name: 'Zwift Click verbinden' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Zwift Click trennen' })).not.toBeInTheDocument()
})

test('warns when only one Click part is connected, in both views', async () => {
  vi.stubGlobal('fetch', vi.fn(() => json(state('connected', { parts: 1, battery_pct: 90 }))))
  const { unmount } = render(<ClickControl compact />)
  expect(await screen.findByRole('status')).toHaveTextContent('Zwift Click: Verbunden · 1 Teil · Batterie 90 %')
  expect(screen.getByText(/Nur ein Teil verbunden/)).toHaveTextContent('Drücke kurz eine Taste an jedem Teil')
  unmount()
  render(<ClickControl />)
  expect(await screen.findByText(/Nur ein Teil verbunden/)).toBeInTheDocument()
})

test('no one-part warning with both parts', async () => {
  vi.stubGlobal('fetch', vi.fn(() => json(state('connected', { parts: 2 }))))
  render(<ClickControl compact />)
  await screen.findByText(/2 Teile/)
  expect(screen.queryByText(/Nur ein Teil verbunden/)).not.toBeInTheDocument()
})

test('an invalid status is reported only until the next valid one (#169)', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    const answers = [state('connected', { parts: 2 }), state('connected', { parts: 3 }),
      state('connected', { parts: 2 })]
    vi.stubGlobal('fetch', vi.fn(() => json(answers.length > 1 ? answers.shift() : answers[0])))
    render(<ClickControl compact />)
    expect(await screen.findByText(/Zwift Click: Verbunden · 2 Teile/)).toBeInTheDocument()
    await vi.advanceTimersByTimeAsync(3000)
    expect(await screen.findByRole('alert')).toHaveTextContent('Ungültiger Zwift-Click-Zustand.')
    await vi.advanceTimersByTimeAsync(3000)
    await vi.waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  } finally { vi.useRealTimers() }
})

test('an action error stays visible across status updates', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    vi.stubGlobal('fetch', vi.fn((url: string) => url === '/api/v1/click/connect'
      ? json({ detail: { code: 'click_not_found', message: 'Kein Zwift Click gefunden.' } }, 409)
      : json(state('disconnected'))))
    render(<ClickControl />)
    fireEvent.click(await screen.findByRole('button', { name: 'Zwift Click verbinden' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Kein Zwift Click gefunden.')
    await vi.advanceTimersByTimeAsync(6000)
    expect(screen.getByRole('alert')).toHaveTextContent('Kein Zwift Click gefunden.')
  } finally { vi.useRealTimers() }
})

test('switches the restart of the minus part and remembers the choice', async () => {
  const fetch = vi.fn((url: string, init?: RequestInit) => url === '/api/v1/click/minus-refresh'
    ? json(state('connected', { parts: 2, minus_refresh: JSON.parse(String(init?.body)).enabled }))
    : json(state('connected', { parts: 2 })))
  vi.stubGlobal('fetch', fetch)
  render(<ClickControl />)
  const box = await screen.findByRole('checkbox', { name: /„−“-Teil alle 40 s neu starten/ })
  expect(box).not.toBeChecked()
  fireEvent.click(box)
  await vi.waitFor(() => expect(box).toBeChecked())
  expect(window.localStorage.getItem('routeride.click.minusRefresh')).toBe('true')
  const puts = fetch.mock.calls.filter(([url]) => url === '/api/v1/click/minus-refresh')
  expect(puts).toHaveLength(1)
  expect(puts[0][1]?.method).toBe('PUT')
})

test('applies a stored choice once at start', async () => {
  window.localStorage.setItem('routeride.click.minusRefresh', 'true')
  const fetch = vi.fn((url: string) => url === '/api/v1/click/minus-refresh'
    ? json(state('disconnected', { minus_refresh: true }))
    : json(state('disconnected')))
  vi.stubGlobal('fetch', fetch)
  render(<ClickControl />)
  expect(await screen.findByRole('checkbox', { name: /„−“-Teil/ })).toBeChecked()
  expect(fetch.mock.calls.filter(([url]) => url === '/api/v1/click/minus-refresh')).toHaveLength(1)
})

test('header pill: short state, connects on click and shows a failed search short with the full text as hint (#239)', async () => {
  const fetch = vi.fn((url: string) => url === '/api/v1/click/connect'
    ? json({ detail: { code: 'click_not_found', message: 'Kein Zwift Click gefunden. Eine Taste am Click drücken und erneut verbinden.' } }, 409)
    : json(state('disconnected')))
  vi.stubGlobal('fetch', fetch)
  const { container } = render(<ClickControl pill />)
  const chip = await screen.findByRole('button', { name: /Zwift Click: Nicht verbunden\. Zwift Click verbinden/ })
  expect(chip).toHaveTextContent('Zwift Click Nicht verbundenVerbinden')
  expect(container.querySelector('.status-chip')).toHaveClass('tone-neutral')
  fireEvent.click(chip)
  expect(await screen.findByRole('alert')).toHaveTextContent('Kein Zwift Click gefunden. Eine Taste am Click drücken und erneut verbinden.')
  expect(container.querySelector('.status-chip')).toHaveClass('tone-error')
  expect(container.querySelector('.chip-value')).toHaveTextContent('Nicht gefunden')
  expect(container.querySelector('.status-chip')).toHaveAttribute('title', 'Kein Zwift Click gefunden. Eine Taste am Click drücken und erneut verbinden.')
  expect(container.querySelector('.error')).toBeNull()
  // No second attempt on its own: only the one explicit click.
  expect(fetch.mock.calls.filter(([url]) => url === '/api/v1/click/connect')).toHaveLength(1)
})

test('header pill: connected Click is a plain green status with parts and battery (#239)', async () => {
  vi.stubGlobal('fetch', vi.fn(() => json(state('connected', { parts: 1, battery_pct: 80 }))))
  const { container, unmount } = render(<ClickControl pill />)
  expect(await screen.findByRole('status')).toHaveTextContent('Zwift Click Verbunden · 1 Teil · 80 %')
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  expect(container.querySelector('.status-chip')).toHaveClass('tone-warn')
  unmount()
  vi.stubGlobal('fetch', vi.fn(() => json(state('connected', { parts: 2, battery_pct: 95 }))))
  const second = render(<ClickControl pill />)
  expect(await screen.findByRole('status')).toHaveTextContent('Zwift Click Verbunden · 95 %')
  expect(second.container.querySelector('.status-chip')).toHaveClass('tone-ok')
})
