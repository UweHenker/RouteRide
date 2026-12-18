import { describe, expect, it } from 'vitest'
import { validSession, type TrainingSession } from '../src/api/sessions'
import { readySession, runningSession } from './trainingFixture'

const gearReady: TrainingSession = {
  ...readySession, trainer_type: 'ble_gear',
  gear: { ...readySession.gear, load_strategy: 'ftms_gear' },
  load: { mode: 'ftms_gear', raw_torque_nm: null, applied_torque_nm: null, target_power_w: null,
    command_gear: null, limited_by: [], max_torque_nm: 45, max_power_w: 300, torque_rate_nm_s: 5,
    hardware_validated: false, requested_power_w: null },
}

describe('ftms_gear load contract (ADR 0021)', () => {
  it('accepts the ready state the backend sends for Virtuelle Schaltung mit Trainerlast', () => {
    expect(validSession(gearReady)).toBe(true)
  })

  it('accepts a climb clamped by the 10 % grade limit', () => {
    const climbing = {
      ...gearReady, ...{ state: runningSession.state, reason: runningSession.reason },
      grade_pct: 14, applied_grade_pct: 10,
      load: { ...gearReady.load, applied_torque_nm: 30, target_power_w: 220, command_gear: 12,
        raw_torque_nm: 30, requested_power_w: 220, limited_by: ['grade_limit', 'rate_limit'] },
    }
    expect(validSession(climbing)).toBe(true)
  })

  it('still rejects the old 1 Nm/s ramp and unknown flags', () => {
    expect(validSession({ ...gearReady, load: { ...gearReady.load, torque_rate_nm_s: 1 } })).toBe(false)
    expect(validSession({ ...gearReady, load: { ...gearReady.load, limited_by: ['unknown'] } })).toBe(false)
  })
})

describe('Zwift Click gear contract (ADR 0022)', () => {
  it.each(['disconnected', 'connecting', 'connected', 'incompatible', 'lost'])('accepts click_status %s', status => {
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, click_status: status } })).toBe(true)
  })

  it('accepts a gear changed by the Click', () => {
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, input_source: 'click', click_status: 'connected' } })).toBe(true)
  })
})

describe('Automatikgetriebe contract (ADR 0023)', () => {
  it('accepts automatic mode and a manual override with countdown', () => {
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, shift_mode: 'auto', input_source: 'auto' } })).toBe(true)
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, shift_mode: 'manual', auto_resume_s: 12.5, input_source: 'click' } })).toBe(true)
  })

  it('rejects inconsistent automatic states', () => {
    expect(validSession({ ...readySession, gear: { ...readySession.gear, shift_mode: 'auto' } })).toBe(false)
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, shift_mode: 'auto', auto_resume_s: 10 } })).toBe(false)
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, auto_resume_s: 31 } })).toBe(false)
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, cadence_band: [95, 80] } })).toBe(false)
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, target_power_w: 0 } })).toBe(false)
    expect(validSession({ ...gearReady, gear: { ...gearReady.gear, shift_mode: 'sport' } })).toBe(false)
  })
})
