import { describe, expect, it } from 'vitest'
import { pendingWaypoint, positionPrompt, waypointGate } from '../src/features/testWaypoints'
import { runningSession } from './trainingFixture'
const session = (distance_m: number) => ({ ...runningSession, distance_m, length_m: 1500 })
describe('waypoint boundaries and missed prompts', () => {
  it('waits for the correct positions and distinguishes a missed section', () => {
    expect(waypointGate(3, session(349), false, true).enabled).toBe(false)
    expect(waypointGate(3, session(350), false, true).enabled).toBe(true)
    expect(waypointGate(3, session(450), false, true).text).toContain('bereits vorbei')
    expect(waypointGate(4, session(520), true, true).enabled).toBe(false)
    expect(waypointGate(3, session(350), false, false).enabled).toBe(false)
  })
  it('selects tasks by actual distance and never uses paused or stale progress', () => {
    expect(positionPrompt(session(450), false, true)).toContain('hochschalten')
    expect(positionPrompt(session(520), false, true)).toContain('herunterschalten')
    expect(positionPrompt(session(1050), false, true)).toContain('ausrollen')
    expect(positionPrompt({ ...session(1250), state: 'paused' }, false, true)).toContain('pausiert')
    expect(positionPrompt(session(450), true, true)).not.toContain('hochschalten')
    expect(positionPrompt(session(450), false, false)).toBeNull()
  })
  it('retains the first unread prompt across jumps and reconstructs acknowledgements after reload', () => {
    expect(pendingWaypoint(session(1050), [0, 1])).toMatchObject({ at: 350, missed: true })
    expect(pendingWaypoint(session(1050), [0, 1, 2, 3, 4, 5])).toMatchObject({ at: 1050, missed: false })
    expect(pendingWaypoint(session(0), [0])).toBeNull()
  })
})
