import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import MockDemo from '../src/components/MockDemo'
import { demoRequest, type DemoState } from '../src/api/demo'

const disconnected: DemoState = {
  state: 'disconnected', power_w: null, speed_mps: null, cadence_rpm: null,
  sample_age_s: null, grade_pct: null, sample_count: 0, message: 'Getrennt.',
}
const connected: DemoState = {
  ...disconnected, state: 'connected', power_w: 150, speed_mps: 5,
  cadence_rpm: 80, sample_age_s: 0.2, sample_count: 1, message: 'Verbunden.',
}
function reply(data: DemoState) {
  return { ok: true, json: async () => data }
}

describe('mock demo', () => {
  it('connects and renders SI values with display units', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(reply(disconnected))
      .mockResolvedValue(reply(connected))
    vi.stubGlobal('fetch', fetchMock)
    render(<MockDemo />)
    const connect = await screen.findByRole('button', { name: 'Mock verbinden' })
    await waitFor(() => expect(connect).toBeEnabled())
    fireEvent.click(connect)
    expect(await screen.findByText('150 W')).toBeInTheDocument()
    expect(screen.getByText('18 km/h')).toBeInTheDocument()
    expect(screen.getByText('80 rpm')).toBeInTheDocument()
    expect(screen.getByText(/Letzter Messwert vor 0.2 s/)).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/demo/actions', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ action: 'connect' }),
    }))
  })

  it('shows unknown metrics rather than zero', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({
      ...connected, power_w: null, cadence_rpm: null,
    })))
    render(<MockDemo />)
    expect(await screen.findAllByText('Unbekannt')).toHaveLength(2)
    expect(screen.queryByText('0 W')).not.toBeInTheDocument()
  })

  it('confirms a grade then clears the load on stop', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(reply(connected))
      .mockResolvedValueOnce(reply({ ...connected, grade_pct: 3 }))
      .mockResolvedValue(reply(connected))
    vi.stubGlobal('fetch', fetchMock)
    render(<MockDemo />)
    await screen.findByText('150 W')
    fireEvent.click(screen.getByRole('button', { name: 'Steigung übernehmen' }))
    expect(await screen.findByText('3 %')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mock-Last stoppen' }))
    await waitFor(() => expect(screen.getByTestId('applied-grade')).toHaveTextContent('Keine Lastvorgabe'))
  })

  it('blocks commands in fault and requires explicit reconnect', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({
      ...disconnected, state: 'fault', message: 'Abbruch simuliert.',
    })))
    render(<MockDemo />)
    expect(await screen.findByText('Verbindung verloren')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Steigung übernehmen' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Mock verbinden' })).toBeEnabled()
    expect(screen.getByTestId('power')).toHaveTextContent('—')
  })

  it('reports API failure and hides old measurements', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<MockDemo />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Messwerte sind nicht aktuell')
    expect(screen.getByTestId('power')).toHaveTextContent('—')
    expect(screen.getByRole('button', { name: 'Mock-Last stoppen' })).toBeDisabled()
  })

  it('handles rejected commands without showing a confirmed grade', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(reply(connected))
      .mockResolvedValue({ ok: false }))
    render(<MockDemo />)
    await screen.findByText('150 W')
    fireEvent.click(screen.getByRole('button', { name: 'Steigung übernehmen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Demo-Befehl fehlgeschlagen')
    expect(screen.getByTestId('applied-grade')).toHaveTextContent('Keine Lastvorgabe')
  })

  it('rejects malformed API data', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ state: 'connected' }),
    }))
    await expect(demoRequest(new AbortController().signal)).rejects.toThrow('Ungültige Demo-Antwort')
  })
})
