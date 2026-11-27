import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import PhysicsPreview from '../src/components/PhysicsPreview'
import { previewPhysics, type PhysicsRequest } from '../src/api/physics'

const input: PhysicsRequest = { power_w: 200, grade_pct: 0, initial_speed_mps: 0,
  total_mass_kg: 85, wind_mps: 0, duration_s: 10 }
const result = { speed_mps: 5, distance_m: 30, integrated_s: 10, blocked_reason: null }
const submit = () => fireEvent.click(screen.getByRole('button', { name: 'Fahrt berechnen' }))
const response = (data: unknown) => ({ ok: true, json: async () => data })

describe('physics preview', () => {
  it('calculates only after a user action and sends SI units', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response(result))
    vi.stubGlobal('fetch', fetchMock)
    render(<PhysicsPreview />)
    expect(fetchMock).not.toHaveBeenCalled()
    fireEvent.change(screen.getByLabelText('Ausgangsgeschwindigkeit (km/h)'), { target: { value: '18' } })
    submit()
    expect(await screen.findByText('18,0 km/h')).toBeInTheDocument()
    expect(screen.getByText('30,0 m')).toBeInTheDocument()
    expect(screen.getByText('10,0 Sekunden berechnet.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/physics/preview', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ ...input, initial_speed_mps: 5 }),
    }))
  })

  it('sends missing power as null and explains why no movement was calculated', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ speed_mps: 5, distance_m: 0,
      integrated_s: 0, blocked_reason: 'missing_power' }))
    vi.stubGlobal('fetch', fetchMock)
    render(<PhysicsPreview />)
    fireEvent.click(screen.getByRole('checkbox', { name: 'Leistungswert fehlt' }))
    expect(screen.getByLabelText('Leistung (W)')).toBeDisabled()
    submit()
    expect(await screen.findByText('Berechnung angehalten: Leistungswert fehlt.')).toBeInTheDocument()
    expect(screen.getByText('0,0 m')).toBeInTheDocument()
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).power_w).toBeNull()
  })

  it('sends zero watts as a number and clears stale results after edits', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response(result))
    vi.stubGlobal('fetch', fetchMock)
    render(<PhysicsPreview />)
    fireEvent.change(screen.getByLabelText('Leistung (W)'), { target: { value: '0' } })
    submit()
    await screen.findByText('30,0 m')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).power_w).toBe(0)
    fireEvent.change(screen.getByLabelText('Streckensteigung (%)'), { target: { value: '5' } })
    expect(screen.queryByText('30,0 m')).not.toBeInTheDocument()
  })

  it('shows an error, permits retry and clears the error on success', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce({ ok: false,
      json: async () => ({ detail: { message: 'Ungültige Eingaben.' } }),
    }).mockResolvedValue(response(result)))
    render(<PhysicsPreview />)
    submit()
    expect(await screen.findByRole('alert')).toHaveTextContent('Ungültige Eingaben.')
    submit()
    expect(await screen.findByText('30,0 m')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('reports a network failure without a successful result', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Verbindung unterbrochen.')))
    render(<PhysicsPreview />)
    submit()
    expect(await screen.findByRole('alert')).toHaveTextContent('Verbindung unterbrochen.')
    expect(screen.queryByText('30,0 m')).not.toBeInTheDocument()
  })

  it('prevents duplicate requests, disables edits and aborts on unmount', async () => {
    const fetchMock = vi.fn<typeof fetch>(() => new Promise<Response>(() => {}))
    vi.stubGlobal('fetch', fetchMock)
    const { unmount } = render(<PhysicsPreview />)
    submit()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Wird berechnet …' })).toBeDisabled())
    expect(screen.getByLabelText('Leistung (W)')).toBeDisabled()
    expect(screen.getByLabelText('Berechnungszeit (s)')).toBeDisabled()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const signal = fetchMock.mock.calls[0][1]?.signal
    unmount()
    expect(signal?.aborted).toBe(true)
  })

  it('also explains an unknown grade returned by the engine', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ speed_mps: 0, distance_m: 0,
      integrated_s: 0, blocked_reason: 'missing_grade' })))
    render(<PhysicsPreview />)
    submit()
    expect(await screen.findByText('Berechnung angehalten: Steigung unbekannt.')).toBeInTheDocument()
  })

  it.each([null, {}, { ...result, speed_mps: -1 }, { ...result, distance_m: Infinity },
    { ...result, integrated_s: 11 }, { ...result, blocked_reason: 'unexpected' },
    { ...result, blocked_reason: 'missing_power' },
  ])('rejects malformed successful responses', async invalid => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(invalid)))
    await expect(previewPhysics(input, new AbortController().signal))
      .rejects.toThrow('Ungültige Physikantwort')
  })
})
