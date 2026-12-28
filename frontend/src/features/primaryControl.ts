import type { TrainingSession } from '../api/sessions'

/** After an action the button stays locked this long, so a double click runs only the first action. */
export const CONTROL_SETTLE_MS = 500

export type PrimaryAction = 'start' | 'pause' | 'resume' | 'simulate'
export interface PrimaryControl {
  action: PrimaryAction
  label: string
  /** Accessible name; contains the visible label. */
  name: string
  title: string
  enabled: boolean
}

/** #258: the single start/pause/resume control. A pure function of the actual ride state, so it can never
 * disagree with it; there is no state machine of its own. */
export function primaryControl(c: {
  session: TrainingSession | null | undefined
  start: { enabled: boolean; title: string; instruction: string }
  /** The simulation box is ticked and no ride is prepared (#216). */
  simulationStart: boolean; canSimulate: boolean; hasRoute: boolean
  busy: boolean; exiting: boolean
}): PrimaryControl {
  if (c.simulationStart) return { action: 'simulate', label: 'Simulation starten', name: 'Simulation starten', enabled: c.canSimulate,
    title: c.canSimulate ? 'Strecke ohne Trainer im Zeitraffer abfahren'
      : c.hasRoute ? 'Simulation wird vorbereitet …' : 'Zuerst eine Strecke über „Strecke importieren“ laden.' }
  // Pausing stays possible while the live data is stale: the ride may still be running in the backend.
  if (c.session?.state === 'running') return { action: 'pause', label: 'Pause', name: 'Pause', title: 'Training pausieren',
    enabled: !c.busy && !c.exiting }
  const paused = c.session?.state === 'paused'
  const name = paused ? 'Fortsetzen' : 'Training starten'
  return { action: paused ? 'resume' : 'start', label: paused ? 'Fortsetzen' : 'Start', name, enabled: c.start.enabled,
    title: c.start.enabled ? name : `${c.start.title} ${c.start.instruction}` }
}
