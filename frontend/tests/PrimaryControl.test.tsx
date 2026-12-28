import { describe, expect, it } from 'vitest'
import { primaryControl } from '../src/features/primaryControl'
import type { TrainingPhase, TrainingSession } from '../src/api/sessions'
import { readySession } from './trainingFixture'

const allowed = { enabled: true, title: 'Start ist möglich.', instruction: '' }
const denied = { enabled: false, title: 'Der Leistungswert fehlt.', instruction: 'Tritt kurz.' }
const control = (state: TrainingPhase | null, extra: Partial<Parameters<typeof primaryControl>[0]> = {}) => primaryControl({
  session: state ? { ...readySession, state } as TrainingSession : null, start: allowed,
  simulationStart: false, canSimulate: false, hasRoute: true, busy: false, exiting: false, ...extra })

describe('start/pause/resume control (#258)', () => {
  it.each([['ready', 'start', 'Start'], ['running', 'pause', 'Pause'], ['paused', 'resume', 'Fortsetzen']] as const)(
    'shows %s as %s', (state, action, label) => {
      expect(control(state)).toMatchObject({ action, label, enabled: true })
      expect(control(state).name).toContain(label === 'Start' ? 'starten' : label)
    })
  it('keeps the start conditions and says why start is not possible', () => {
    for (const state of ['ready', 'paused'] as const) {
      expect(control(state, { start: denied })).toMatchObject({ enabled: false, title: 'Der Leistungswert fehlt. Tritt kurz.' })
    }
  })
  it('allows pause independent of the start conditions, but not during a command or exit', () => {
    expect(control('running', { start: denied }).enabled).toBe(true)
    expect(control('running', { busy: true }).enabled).toBe(false)
    expect(control('running', { exiting: true }).enabled).toBe(false)
  })
  it.each(['disconnected', 'connecting', 'finished', 'fault'] as const)('offers no action beyond start in %s', state => {
    expect(control(state, { start: denied })).toMatchObject({ action: 'start', enabled: false })
  })
  it('starts the simulation while its box is ticked', () => {
    expect(control(null, { simulationStart: true, canSimulate: true })).toMatchObject({ action: 'simulate', enabled: true })
    expect(control(null, { simulationStart: true, hasRoute: false })).toMatchObject({ enabled: false, title: expect.stringMatching(/Strecke/) })
  })
})
