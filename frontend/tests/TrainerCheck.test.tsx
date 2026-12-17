import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import TrainerCheck from '../src/components/TrainerCheck'

const token = '7d0c8c2e-3f0b-4f5e-9a51-0c1f5d2b9e11'
const result = {
  name: 'KICKR CORE 809F', duration_s: 15, connection_lost: false, control_point_present: true,
  features: { machine_bits_hex: '0000548b', target_bits_hex: '0000e00c', machine: ['Kadenz', 'Leistungsmessung'], target: ['Zielleistung (ERG)', 'Fahrsimulation'] },
  power_range: { minimum_w: 0, maximum_w: 2000, increment_w: 1 }, power_range_error: null,
  samples: [
    { elapsed_s: 1, flags_hex: '0244', raw_hex: '44 02 08 07 a0 00 96 00 78', power_w: 0, cadence_rpm: 80, speed_kmh: 18, error: null },
    { elapsed_s: 2, flags_hex: '0264', raw_hex: '64 02 08 07 a0 00 05 96 00', power_w: null, cadence_rpm: null, speed_kmh: null, error: 'Resistance Level layout requires hardware-specific validation' },
  ],
  dropped_samples: 0, decoded_samples: 1, flags_seen: ['0244', '0264'], writes_sent: 0,
}
const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))
afterEach(() => vi.unstubAllGlobals())

test('searches in check mode, checks read-only and shows range, flags and raw frames', async () => {
  const fetch = vi.fn()
    .mockImplementationOnce(() => json({ devices: [{ id: token, name: 'KICKR CORE 809F', kind: 'ble_check' }] }))
    .mockImplementationOnce(() => json(result))
  vi.stubGlobal('fetch', fetch)
  render(<TrainerCheck />)
  expect(screen.getByText(/keine Steuerbefehle/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Prüfen (etwa 15 s)' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Trainer suchen' }))
  const check = screen.getByRole('button', { name: 'Prüfen (etwa 15 s)' })
  await vi.waitFor(() => expect(check).toBeEnabled())
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ mode: 'ble_check' })
  fireEvent.click(check)
  expect(await screen.findByText('0–2000 W in 1-W-Schritten')).toBeInTheDocument()
  expect(fetch.mock.calls[1][0]).toBe('/api/v1/trainers/check')
  expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ id: token })
  expect(screen.getByText('Zielleistung (ERG), Fahrsimulation')).toBeInTheDocument()
  expect(screen.getByText('0x0244, 0x0264')).toBeInTheDocument()
  expect(screen.getByText('0 W · 80 U/min · 18 km/h')).toBeInTheDocument()
  expect(screen.getByText(/Einige Pakete konnte RouteRide nicht lesen/)).toBeInTheDocument()
  expect(screen.getByText('44 02 08 07 a0 00 96 00 78')).toBeInTheDocument()
  // The selection was consumed; a new check needs a new search.
  expect(screen.getByRole('button', { name: 'Prüfen (etwa 15 s)' })).toBeDisabled()
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('shows backend errors and rejects results that claim control writes', async () => {
  vi.stubGlobal('fetch', vi.fn()
    .mockImplementationOnce(() => json({ detail: { message: 'Bluetooth ist nicht aktiviert. MockTrainer verwenden.' } }, 409)))
  render(<TrainerCheck />)
  fireEvent.click(screen.getByRole('button', { name: 'Trainer suchen' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Bluetooth ist nicht aktiviert')

  vi.stubGlobal('fetch', vi.fn()
    .mockImplementationOnce(() => json({ devices: [{ id: token, name: 'KICKR', kind: 'ble_check' }] }))
    .mockImplementationOnce(() => json({ ...result, writes_sent: 1 })))
  fireEvent.click(screen.getByRole('button', { name: 'Trainer suchen' }))
  const check = screen.getByRole('button', { name: 'Prüfen (etwa 15 s)' })
  await vi.waitFor(() => expect(check).toBeEnabled())
  fireEvent.click(check)
  expect(await screen.findByRole('alert')).toHaveTextContent('Ungültiges Prüfergebnis.')
})
