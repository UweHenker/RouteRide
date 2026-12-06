import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { TrainingSession } from '../src/api/sessions'
import { validSession } from '../src/api/sessions'
import { scanTrainers } from '../src/api/trainers'
import TrainerSelection from '../src/components/TrainerSelection'
import GearControls from '../src/components/GearControls'
import LoadControls from '../src/components/LoadControls'
import { readySession } from './trainingFixture'

const state: TrainingSession = { ...readySession, trainer_type: 'ble_gear', state: 'running',
  gear: { ...readySession.gear, load_strategy: 'ftms_gear', load_effective: true },
  load: { ...readySession.load, mode: 'ftms_gear', raw_torque_nm: 15, applied_torque_nm: 5,
    target_power_w: 40, command_gear: 12, max_torque_nm: 10, max_power_w: 100, torque_rate_nm_s: 1 } }
describe('physical gear mode', () => {
  it('accepts a confirmed physical target without claiming hardware validation', () => {
    expect(validSession(state)).toBe(true)
    expect(state.load.hardware_validated).toBe(false)
  })
  it('offers an explicit separate scan and keeps preparation passive', async () => {
    const device = { id: '66666666-1111-4444-8888-111111111111', name: 'KICKR CORE 809F', kind: 'ble_gear' }
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ devices: [device] }) })
    vi.stubGlobal('fetch', fetch)
    render(<TrainerSelection value={null} disabled={false} onChange={vi.fn()} onBusy={vi.fn()} />)
    expect(fetch).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Virtuelle Schaltung mit Trainerlast'))
    fireEvent.click(screen.getByRole('button', { name: 'Trainer für virtuelle Schaltung suchen' }))
    await screen.findByRole('option', { name: /KICKR CORE 809F/ })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/trainers/scan', expect.objectContaining({
      body: JSON.stringify({ mode: 'ble_gear' }),
    }))
    expect(await scanTrainers('ble_gear', new AbortController().signal)).toEqual([device])
  })
  it('retains user shifting and displays the actual command target', () => {
    const shift = vi.fn()
    render(<><GearControls session={state} busy={false} stale={false} onShift={shift} />
      <LoadControls session={state} busy={false} stale={false} onMode={vi.fn()} /></>)
    fireEvent.click(screen.getByRole('button', { name: 'Einen Gang hochschalten' }))
    expect(shift).toHaveBeenCalledWith({ direction: 1 })
    expect(screen.getByText('Bestätigte Sollleistung')).toBeInTheDocument()
    expect(screen.getByText('40 W')).toBeInTheDocument()
    expect(screen.queryByLabelText('Lastmodus dieser Einheit')).not.toBeInTheDocument()
  })
  it('hides stale power and torque rather than showing previous confirmed targets', () => {
    render(<LoadControls session={state} busy={false} stale onMode={vi.fn()} />)
    expect(screen.getAllByText('Unbekannt')).toHaveLength(3)
    expect(screen.queryByText('40 W')).not.toBeInTheDocument()
  })
})

it.each([{ target_power_w: 101 }, { applied_torque_nm: 11 }])('rejects outputs exceeding physical-mode limits', override => {
  expect(validSession({ ...state, load: { ...state.load, ...override } })).toBe(false)
})
it('rejects a physical load contract on a different trainer mode', () => {
  expect(validSession({ ...state, trainer_type: 'mock' })).toBe(false)
})
