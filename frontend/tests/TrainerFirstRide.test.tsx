import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import TrainerFirstRide from '../src/components/TrainerFirstRide'
import { trainerTest, type TrainerTest } from '../src/api/commissioning'

const sid = '00000000-0000-4000-8000-000000000001'
const tid = '00000000-0000-4000-8000-000000000002'
const base: TrainerTest = {
  session_id: sid, source: 'ble_test', state: 'ready', status: 'idle', test_id: null,
  reason: 'not_started', can_start: true, target_power_w: 20,
  power_range: { min_w: 0, max_w: 1000, step_w: 1 }, capability_note: 'Bereit.',
  remaining_s: 0, stop_confirmed: null, power_w: 150, cadence_rpm: 80,
  sample_age_s: 0, hardware_validated: false,
}
const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status })
afterEach(() => vi.unstubAllGlobals())

test('without a session only explains preparation and never fetches or starts', () => {
  const fetch = vi.fn(), onImport = vi.fn()
  vi.stubGlobal('fetch', fetch)
  render(<TrainerFirstRide sessionId={null} canControl onImport={onImport} onBusy={vi.fn()} />)
  expect(screen.getByText('Noch keine Fahrt vorbereitet.')).toBeVisible()
  fireEvent.click(screen.getByText('Strecke und Trainer vorbereiten'))
  expect(onImport).toHaveBeenCalledTimes(1)
  expect(fetch).not.toHaveBeenCalled()
})

test('requires explicit consent then sends exactly one start and matching stop', async () => {
  const active = { ...base, can_start: false, status: 'running', test_id: tid, reason: 'testing', remaining_s: 10 }
  const ended = { ...active, status: 'finished', state: 'finished', reason: 'user_stopped', remaining_s: 0, stop_confirmed: true }
  const fetch = vi.fn().mockImplementation((_url, init) => {
    if (!init.method) return Promise.resolve(response(base))
    return Promise.resolve(response(JSON.parse(init.body).action === 'start' ? active : ended))
  })
  vi.stubGlobal('fetch', fetch)
  const onBusy = vi.fn()
  render(<TrainerFirstRide sessionId={sid} canControl onImport={vi.fn()} onBusy={onBusy} />)
  expect(await screen.findByText('Simulierter Bluetooth-Testtrainer')).toBeVisible()
  const start = screen.getByRole('button', { name: 'Leistungstest starten' })
  expect(start).toBeDisabled()
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(start)
  expect(await screen.findByText(/Begrenzter Leistungstest läuft/)).toBeVisible()
  const calls = fetch.mock.calls.filter(c => c[1].method === 'POST')
  expect(calls).toHaveLength(1)
  expect(JSON.parse(calls[0][1].body)).toEqual({ action: 'start', confirmed: true, test_id: null })
  expect(onBusy).toHaveBeenLastCalledWith(true)
  fireEvent.click(screen.getByRole('button', { name: 'Leistungstest sofort beenden' }))
  expect(await screen.findByText(/Stop vom Trainer bestätigt/)).toBeVisible()
  expect(JSON.parse(fetch.mock.calls.filter(c => c[1].method === 'POST')[1][1].body))
    .toEqual({ action: 'stop', confirmed: true, test_id: tid })
  expect(onBusy).toHaveBeenLastCalledWith(false)
})

test('readers see measurements but cannot authorize or mutate', async () => {
  const fetch = vi.fn().mockImplementation(() => Promise.resolve(response(base)))
  vi.stubGlobal('fetch', fetch)
  render(<TrainerFirstRide sessionId={sid} canControl={false} onImport={vi.fn()} onBusy={vi.fn()} />)
  await screen.findByText('150 W')
  expect(screen.getByRole('checkbox')).toBeDisabled()
  expect(screen.getByText('Leistungstest starten')).toBeDisabled()
  expect(fetch.mock.calls.every(c => !c[1].method)).toBe(true)
})

test('unconfirmed stop is prominent and does not advertise compatibility', async () => {
  vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(response({
    ...base, can_start: false, status: 'fault', state: 'fault', test_id: tid,
    reason: 'command_failed', stop_confirmed: false,
  }))))
  render(<TrainerFirstRide sessionId={sid} canControl onImport={vi.fn()} onBusy={vi.fn()} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Stop nicht bestätigt')
  expect(screen.getByText(/schaltet keine Strecken- oder Cog-Steuerung frei/)).toBeVisible()
})

test('failed start is not retried and unmount aborts pending status', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(response(base)).mockResolvedValueOnce(response({
    detail: { message: 'Verbindung verloren.' },
  }, 409))
  vi.stubGlobal('fetch', fetch)
  const { unmount } = render(<TrainerFirstRide sessionId={sid} canControl onImport={vi.fn()} onBusy={vi.fn()} />)
  await screen.findByText('150 W')
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByText('Leistungstest starten'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Verbindung verloren.')
  expect(fetch.mock.calls.filter(c => c[1].method === 'POST')).toHaveLength(1)
  const signal = fetch.mock.calls[0][1].signal
  unmount()
  expect(signal.aborted).toBe(true)
})

test('rejects changed session identities, non-finite metrics and unsafe targets', async () => {
  for (const change of [{ session_id: tid }, { target_power_w: 300 }, { power_w: -1 },
    { remaining_s: 11 }, { hardware_validated: true }, { status: 'running', test_id: null }]) {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...base, ...change })))
    await expect(trainerTest(sid, new AbortController().signal)).rejects.toThrow('Ungültiger')
  }
})

test('delayed read from before a command cannot replace its running result', async () => {
  let release: ((value: Response) => void) | undefined
  let reads = 0
  const fetch = vi.fn().mockImplementation((_url, init) => {
    if (init.method) return Promise.resolve(response({
      ...base, can_start: false, status: 'running', test_id: tid, reason: 'testing', remaining_s: 10,
    }))
    reads++
    if (reads === 1) return Promise.resolve(response(base))
    return new Promise<Response>(resolve => { release = resolve })
  })
  vi.stubGlobal('fetch', fetch)
  render(<TrainerFirstRide sessionId={sid} canControl onImport={vi.fn()} onBusy={vi.fn()} />)
  await screen.findByText('150 W')
  await waitFor(() => expect(reads).toBe(2), { timeout: 2000 })
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByText('Leistungstest starten'))
  await screen.findByText(/Begrenzter Leistungstest läuft/)
  release!(response(base))
  await waitFor(() => expect(screen.getByText(/Begrenzter Leistungstest läuft/)).toBeVisible())
})

test('can stop while the start request is still waiting for a trainer response', async () => {
  const active = { ...base, can_start: false, status: 'running', test_id: tid, reason: 'testing', remaining_s: 10 }
  const ended = { ...active, status: 'finished', state: 'finished', reason: 'user_stopped', remaining_s: 0, stop_confirmed: true }
  let answerStart: ((value: Response) => void) | undefined
  let readback: unknown = base
  const fetch = vi.fn().mockImplementation((_url, init) => {
    if (!init.method) return Promise.resolve(response(readback))
    if (JSON.parse(init.body).action === 'start') {
      readback = active
      return new Promise<Response>(resolve => { answerStart = resolve })
    }
    readback = ended
    return Promise.resolve(response(ended))
  })
  vi.stubGlobal('fetch', fetch)
  render(<TrainerFirstRide sessionId={sid} canControl onImport={vi.fn()} onBusy={vi.fn()} />)
  await screen.findByText('Simulierter Bluetooth-Testtrainer')
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByRole('button', { name: 'Leistungstest starten' }))
  const stop = screen.getByRole('button', { name: 'Leistungstest sofort beenden' })
  await waitFor(() => expect(stop).toBeEnabled(), { timeout: 3000 })
  fireEvent.click(stop)
  await screen.findByText(/Stop vom Trainer bestätigt/)
  await act(async () => answerStart?.(response(active)))
  expect(screen.getByText(/Stop vom Trainer bestätigt/)).toBeVisible()
  expect(fetch.mock.calls.filter(call => call[1].method === 'POST').map(call => JSON.parse(call[1].body).action))
    .toEqual(['start', 'stop'])
})

test('fixed 100-W test needs explicit consent and displays requested, confirmed and measured power', async () => {
  const ready: TrainerTest = { ...base, source: 'ble_gear', can_start: false, target_power_w: null,
    can_start_power_steps: true, fixed_mode: false, fixed_requested_w: 0, fixed_confirmed_w: null,
    fixed_phase: 'not_started', fixed_elapsed_s: 0, fixed_max_torque_nm: 30, cadence_rpm: 72 }
  const active = { ...ready, fixed_mode: true, can_start_power_steps: false, status: 'running', test_id: tid,
    fixed_requested_w: 100, fixed_confirmed_w: 100, fixed_phase: 'hold_1', fixed_elapsed_s: 31,
    remaining_s: 59, power_w: 98 }
  const fetch = vi.fn().mockImplementation((_url, init) => Promise.resolve(response(init.method ? active : ready)))
  vi.stubGlobal('fetch', fetch)
  render(<TrainerFirstRide sessionId={sid} canControl onImport={vi.fn()} onBusy={vi.fn()} />)
  const start = await screen.findByRole('button', { name: 'Leistungsstufentest starten' })
  expect(start).toBeDisabled()
  expect(fetch.mock.calls.every(c => !c[1].method)).toBe(true)
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(start)
  expect(await screen.findByText(/Jetzt 100 W halten/)).toBeVisible()
  expect(screen.getByText('98 W')).toBeVisible()
  expect(screen.getAllByText('100 W')).toHaveLength(2)
  expect(JSON.parse(fetch.mock.calls.find(c => c[1].method === 'POST')![1].body))
    .toMatchObject({ action: 'start_power_steps', confirmed: true, test_id: null })
  expect(screen.getByRole('button', { name: 'Leistungsstufentest sofort beenden' })).toBeEnabled()
})
