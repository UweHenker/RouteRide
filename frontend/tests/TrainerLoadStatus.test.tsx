import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import TrainerLoadStatus from '../src/components/TrainerLoadStatus'
import { readySession, runningSession } from './trainingFixture'
import type { TrainingSession } from '../src/api/sessions'

const physical: TrainingSession = {
  ...runningSession, trainer_type: 'ble_gear',
  load: { mode: 'ftms_gear', raw_torque_nm: 30, requested_power_w: 251,
    applied_torque_nm: 10, target_power_w: 83, command_gear: 12,
    limited_by: ['torque_limit'], max_torque_nm: 10, max_power_w: 100,
    torque_rate_nm_s: 1, hardware_validated: false },
}

describe('trainer load status', () => {
  it('distinguishes model demand, acknowledged target and measured power at the cap', () => {
    render(<TrainerLoadStatus session={physical} />)
    expect(screen.getByRole('status', { name: 'Trainerlast' })).toHaveTextContent('Streckenmodell: ≈ 251 W')
    expect(screen.getByText(/Bestätigter Sollwert: 83 W/)).toHaveTextContent('Gemessene Leistung: 150 W')
    expect(screen.getByText(/Testgrenze erreicht/)).toHaveTextContent('nur teilweise nachgebildet')
  })
  it('explains coasting without reporting a pause or active restart', () => {
    render(<TrainerLoadStatus session={{ ...physical, reason: 'coasting', cadence_rpm: 0,
      load: { ...physical.load, target_power_w: 0, limited_by: ['coasting'] } }} />)
    expect(screen.getByText(/Ausrollen \/ langsames Treten/)).toHaveTextContent('Fahrt läuft weiter')
    expect(screen.queryByText(/Start \/ Fortsetzen/)).not.toBeInTheDocument()
  })
  it('allows an explicit zero watt start with a measured stopped crank', () => {
    render(<TrainerLoadStatus session={{ ...physical, state: 'ready' }} />)
    expect(screen.getByText(/Start \/ Fortsetzen/)).toHaveTextContent('0 U/min sind gültig')
  })
  it('shows SIM boundaries and keeps virtual gears out of the physical simulation', () => {
    render(<TrainerLoadStatus session={{ ...readySession, trainer_type: 'ble_simulation', grade_pct: 7.6 }} />)
    expect(screen.getByText(/Streckenlast \(SIM\)/)).toHaveTextContent('Gangwahl verändert diesen Modus nicht')
    expect(screen.getByText(/Streckensteigung über der Testgrenze/)).toBeVisible()
  })
  it('does not imply physical control for a read only or mock source', () => {
    render(<TrainerLoadStatus session={readySession} />)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })
})
