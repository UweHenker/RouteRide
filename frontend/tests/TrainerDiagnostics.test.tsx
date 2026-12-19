import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import TrainerDiagnostics from '../src/components/TrainerDiagnostics'
import { getDiagnostics } from '../src/api/diagnostics'
const base = { format: 'routeride-trainer-diagnostics', version: 1, created_at: '2026-11-28T15:00:00Z', bluetooth_enabled: false, trainer: null }
afterEach(() => vi.unstubAllGlobals())
test('empty diagnostic snapshot, explicit refresh and no scanning', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(base)))
  vi.stubGlobal('fetch', fetch)
  render(<TrainerDiagnostics />)
  expect(await screen.findByText(/Noch kein Trainer vorbereitet/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Diagnose aktualisieren' }))
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2))
  expect(fetch.mock.calls.every(c => c[0] === '/api/v1/trainers/diagnostics')).toBe(true)
})
test('zero values remain known, feature bits and telemetry-only shown', async () => {
  vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(new Response(JSON.stringify({ ...base, trainer: {
    source: 'ble_test', state: 'paused', reason: 'missing_power', connected: true, fresh: true,
    sample_age_s: 0, sample_timeout_s: 5, power_w: 0, cadence_rpm: null, trainer_speed_mps: 0,
    capabilities: { simulation: false, telemetry_only: true, min_grade_pct: 0, max_grade_pct: 0 },
    reported_features: { machine_bits: 0, target_bits: 8192 }, hardware_validated: false,
  } })))))
  render(<TrainerDiagnostics />)
  expect(await screen.findByText('0 W')).toBeInTheDocument()
  expect(screen.getAllByText('Unbekannt')).toHaveLength(2)
  expect(screen.getByText('Nur Messwerte')).toBeInTheDocument()
  expect(screen.getByText(/Target 0x00002000/)).toBeInTheDocument()
})
test('failed refresh removes old report and disables download', async () => {
  const fetch = vi.fn().mockImplementationOnce(() => Promise.resolve(new Response(JSON.stringify(base))))
    .mockRejectedValueOnce(new Error('Offline'))
  vi.stubGlobal('fetch', fetch)
  render(<TrainerDiagnostics />)
  await screen.findByText(/Noch kein Trainer/)
  fireEvent.click(screen.getByText('Diagnose aktualisieren'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Offline')
  expect(screen.getByText('Diagnosebericht herunterladen')).toBeDisabled()
})
test('rejects malformed diagnostics', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ ...base, trainer: {} }))))
  await expect(getDiagnostics(new AbortController().signal)).rejects.toThrow('Ungültiger')
})
test('names the local log file of this session (ADR 0031)', async () => {
  const trace = { started_at: '2026-12-18T20:00:00Z', limit: 1024, discarded: 0, events: [],
    log_file: 'routeride-20261218-200000-000000.jsonl', log_file_error: null }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ ...base, trace }))))
  render(<TrainerDiagnostics />)
  expect(await screen.findByText(/Logdatei dieser Sitzung: .*RouteRide\\logs\\routeride-20261218-200000-000000\.jsonl/)).toBeInTheDocument()
})
