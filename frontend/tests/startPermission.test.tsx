import { describe, expect, it } from 'vitest'
import { startPermission, type StartContext } from '../src/features/startPermission'
import { readySession, runningSession, pausedSession } from './trainingFixture'
const base: StartContext = { session: readySession, canControl: true, busy: false, exiting: false, dataStale: false, fresh: true }
describe('shared green arrow permission', () => {
  it('accepts fresh measured zero values for start and explicit resume', () => {
    for (const session of [readySession, pausedSession]) {
      expect(startPermission({ ...base, session: { ...session, power_w: 0, cadence_rpm: 0 } }).enabled).toBe(true)
    }
  })
  it('explains every disabled UI condition without silently enabling it', () => {
    for (const changed of [{ canControl: false }, { busy: true }, { exiting: true }, { dataStale: true }, { fresh: false }, { session: null }, { session: undefined }, { session: runningSession }, { session: { ...readySession, telemetry_ready: false } }, { session: { ...readySession, power_w: null } }]) {
      const p = startPermission({ ...base, ...changed })
      expect(p.enabled).toBe(false)
      expect(p.title.length).toBeGreaterThan(10)
      expect(p.instruction.length).toBeGreaterThan(20)
    }
  })
})
