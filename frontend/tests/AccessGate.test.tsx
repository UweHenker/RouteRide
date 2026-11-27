import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import AccessGate from '../src/components/AccessGate'
import { useAccess } from '../src/features/accessContext'
import { accessRequest } from '../src/api/access'
import { apiFetch, setCSRF } from '../src/api/request'

const anonymous = { mode: 'lan', authenticated: false, can_control: false,
  controller_present: false, lease_remaining_s: 0, csrf_token: null }
const reader = { ...anonymous, authenticated: true, csrf_token: 'x'.repeat(43) }
const owner = { ...reader, can_control: true, controller_present: true, lease_remaining_s: 60 }
const local = { ...anonymous, mode: 'local', authenticated: true, can_control: true, controller_present: true }
const response = (data: unknown, status = 200) => ({ ok: status < 400, status, json: async () => data })
function Controls() {
  const { canControl } = useAccess()
  return <button disabled={!canControl}>Trainingskommando</button>
}
describe('LAN access and controller UI', () => {
  it('keeps private views behind login, then requires explicit control acquisition', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response(anonymous))
      .mockResolvedValueOnce(response(reader)).mockResolvedValueOnce(response(owner))
      .mockResolvedValueOnce(response(reader)).mockResolvedValueOnce(response(anonymous))
    vi.stubGlobal('fetch', fetchMock)
    render(<AccessGate><Controls /></AccessGate>)
    const input = await screen.findByLabelText('Zugangscode')
    expect(screen.queryByRole('button', { name: 'Trainingskommando' })).not.toBeInTheDocument()
    expect(input).toHaveAttribute('type', 'password')
    fireEvent.change(input, { target: { value: 'synthetic-test-code-32-chars' } })
    fireEvent.click(screen.getByRole('button', { name: 'Anmelden' }))
    expect(await screen.findByRole('button', { name: 'Trainingskommando' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Steuerung übernehmen' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Trainingskommando' })).toBeEnabled())
    const headers = fetchMock.mock.calls[2][1].headers as Headers
    expect(headers.get('X-RouteRide-CSRF')).toBe(reader.csrf_token)
    fireEvent.click(screen.getByRole('button', { name: 'Steuerung freigeben' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Trainingskommando' })).toBeDisabled())
    fireEvent.click(screen.getByRole('button', { name: 'Abmelden' }))
    expect(await screen.findByLabelText('Zugangscode')).toHaveValue('')
  })
  it('keeps local development usable without a login', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(local)))
    render(<AccessGate><Controls /></AccessGate>)
    expect(await screen.findByRole('button', { name: 'Trainingskommando' })).toBeEnabled()
    expect(screen.queryByLabelText('Zugangscode')).not.toBeInTheDocument()
  })
  it('shows login errors without revealing private views', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response(anonymous))
      .mockResolvedValue(response({ detail: { message: 'Zugangscode ist ungültig.' } }, 401)))
    render(<AccessGate><Controls /></AccessGate>)
    fireEvent.change(await screen.findByLabelText('Zugangscode'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'Anmelden' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Zugangscode ist ungültig.')
    expect(screen.queryByRole('button', { name: 'Trainingskommando' })).not.toBeInTheDocument()
  })
  it('revokes local control on a failed renewal and never reacquires automatically', async () => {
    vi.useFakeTimers()
    try {
      const fetchMock = vi.fn().mockResolvedValueOnce(response(owner))
        .mockRejectedValue(new Error('offline'))
      vi.stubGlobal('fetch', fetchMock)
      render(<AccessGate><Controls /></AccessGate>)
      await act(async () => { await Promise.resolve() })
      expect(screen.getByRole('button', { name: 'Trainingskommando' })).toBeEnabled()
      await act(async () => { await vi.advanceTimersByTimeAsync(15000) })
      expect(screen.getByRole('button', { name: 'Trainingskommando' })).toBeDisabled()
      expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/access/control/renew')
      expect(fetchMock.mock.calls.every(c => c[0] !== '/api/v1/access/control')).toBe(true)
    } finally { vi.useRealTimers() }
  })
  it('removes private views when an authenticated request receives 401', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response(reader))
      .mockResolvedValueOnce(response({}, 401)).mockResolvedValue(response(anonymous))
    vi.stubGlobal('fetch', fetchMock)
    render(<AccessGate><Controls /></AccessGate>)
    await screen.findByRole('button', { name: 'Trainingskommando' })
    await act(async () => { await apiFetch('/api/v1/routes') })
    expect(await screen.findByLabelText('Zugangscode')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Trainingskommando' })).not.toBeInTheDocument()
  })
  it('rejects malformed authorization contracts', async () => {
    setCSRF(null)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...reader, csrf_token: null })))
    await expect(accessRequest(new AbortController().signal)).rejects.toThrow('Ungültige Zugriffsantwort')
  })
})
