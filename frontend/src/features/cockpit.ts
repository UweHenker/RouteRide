import type { TrainingSession } from '../api/sessions'
import { trainerLabels } from '../api/trainers'

/** Presentation helpers of the cockpit (#204, #207, ADR 0051); they only read the session state. */

/** Where a value comes from: shown next to it so measured and estimated values stay apart. */
export type ValueSource = 'measured' | 'computed' | 'route' | 'estimated'
export const sourceLabels: Record<ValueSource, string> = {
  measured: 'gemessen', computed: 'berechnet', route: 'Strecke', estimated: 'geschätzt',
}

/** Average speed of the original ride up to the same active time, in km/h; null without timestamps. */
export function originalPaceKmh(session: TrainingSession | null | undefined, stale: boolean): number | null {
  if (!session || stale || session.original.status !== 'available' || session.original.distance_m === null
    || session.elapsed_s <= 0) return null
  return session.original.distance_m / session.elapsed_s * 3.6
}

/** Minimum half width of the schematic gap line, so a few metres do not fill the whole line. */
const MIN_GAP_SCALE_M = 50
/** Positions in percent on the schematic line: the middle between both, scaled by the gap. */
export function gapPositions(delta_m: number): { training_pct: number; original_pct: number } {
  const half = Math.max(MIN_GAP_SCALE_M, Math.abs(delta_m)) * 1.25
  const shift = delta_m / 2 / half * 50
  return { training_pct: 50 + shift, original_pct: 50 - shift }
}

/** Share of the route already ridden, 0–100; null while unknown. */
export function progressPct(session: TrainingSession | null | undefined, stale: boolean): number | null {
  if (!session || stale || !(session.length_m > 0)) return null
  return Math.min(100, Math.max(0, session.distance_m / session.length_m * 100))
}

export type ChipTone = 'ok' | 'warn' | 'error' | 'neutral'
export interface StatusChip { label: string; value: string; tone: ChipTone }

const trainerName = (kind: TrainingSession['trainer_type']) => kind === 'mock' ? 'MockTrainer, keine Hardware' : trainerLabels[kind]

/** Trainer chip from the actual session state: connected only while a session holds the trainer. */
export function trainerChip(session: TrainingSession | null | undefined, stale: boolean, searching: string | null): StatusChip {
  if (stale) return { label: 'Trainer', value: 'Zustand unbekannt', tone: 'warn' }
  if (session === undefined) return { label: 'Trainer', value: 'Wird geladen …', tone: 'neutral' }
  const name = session ? trainerName(session.trainer_type) : null
  if (!session || ['finished', 'disconnected'].includes(session.state)) {
    return { label: 'Trainer', value: searching ?? 'Nicht verbunden', tone: 'neutral' }
  }
  // #216: a simulation has no trainer at all; say so instead of "verbunden".
  if (session.simulation_speed) return { label: 'Trainer', value: `Simulation ohne Trainer · ${session.simulation_speed}×`, tone: 'warn' }
  if (session.state === 'fault') return { label: 'Trainer', value: `${name} · Fehler`, tone: 'error' }
  if (session.state === 'connecting') return { label: 'Trainer', value: `${name} · verbindet`, tone: 'warn' }
  return { label: 'Trainer', value: `${name} · verbunden`, tone: session.trainer_type === 'mock' ? 'neutral' : 'ok' }
}

const recordingValues: Record<TrainingSession['recording_status'], [string, ChipTone]> = {
  disabled: ['Aus', 'neutral'], not_started: ['Startet mit der Fahrt', 'neutral'],
  recording: ['Läuft', 'ok'], saved: ['Gespeichert', 'ok'], error: ['Unvollständig', 'error'],
}
export function recordingChip(session: TrainingSession | null | undefined, stale: boolean): StatusChip {
  if (stale || !session) return { label: 'Aufzeichnung', value: stale ? 'Zustand unbekannt' : '—', tone: stale ? 'warn' : 'neutral' }
  const [value, tone] = recordingValues[session.recording_status]
  return { label: 'Aufzeichnung', value, tone }
}

export const phaseTones: Record<TrainingSession['state'], ChipTone> = {
  disconnected: 'neutral', connecting: 'warn', ready: 'ok', running: 'ok', paused: 'warn', finished: 'neutral', fault: 'error',
}

/** What to do next while there is no ride yet; shown at the bottom right of the control bar. */
export function preparationHint({ hasRoute, simulate, quickStart, automatic, trainerReady }: {
  hasRoute: boolean; simulate: boolean; quickStart: boolean; automatic: boolean; trainerReady: boolean
}): string {
  if (!hasRoute) return simulate ? 'Strecke laden und „Simulation starten“ drücken.'
    : quickStart ? 'Streckendatei über das Menü auswählen.' : 'Strecke über das Menü auswählen und vorbereiten.'
  if (simulate) return 'Strecke geladen. „Simulation starten“ drücken.'
  if (quickStart && automatic) return 'Strecke geladen. Die Vorbereitung folgt, sobald der Trainer gefunden ist.'
  return quickStart && !trainerReady ? 'Strecke geladen. Es fehlt noch der Trainer.' : 'Strecke geladen. Als Nächstes das Training vorbereiten.'
}
