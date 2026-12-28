import type { TightCurve } from '../api/routes'

/** Curve zoom of the live map (#259, ADR 0059): Z on the open road, Z+1 while a tight curve comes closer,
 * Z+2 just before and in it, then back to Z. Pure functions of the route distance; only the map view. */
export const APPROACH_M = 100
export const CLOSE_M = 30
// At higher speed the same distances pass too quickly to see anything: keep these times as well.
export const APPROACH_S = 8
export const CLOSE_S = 3
/** The zoom goes back only this far behind the end of the curve. */
export const AFTER_CURVE_M = 10
/** With less open road than this before the next approach, the zoom stays instead of flickering. */
export const HOLD_GAP_M = 50

export type CurveStage = 0 | 1 | 2
export interface CurveZoomState {
  stage: CurveStage
  /** Zoom level before the first curve; restored behind the last one. */
  base: number
  /** Route distance at which this curve (or series of curves) is over. */
  until_m: number
  /** The rider zoomed by hand: leave the map alone until the curve is over. */
  suspended: boolean
  /** Last route distance, to notice a jump backwards. */
  distance_m: number
}

export function approachDistances(speed_mps: number): { approach_m: number; close_m: number } {
  const speed = Number.isFinite(speed_mps) ? Math.max(0, speed_mps) : 0
  return { approach_m: Math.max(APPROACH_M, speed * APPROACH_S), close_m: Math.max(CLOSE_M, speed * CLOSE_S) }
}

/** Next state, or null on the open road. Within one curve or series the stage never decreases, so the
 * map neither flickers when the speed changes nor zooms further with every curve. */
export function nextCurveZoom(state: CurveZoomState | null, curves: readonly TightCurve[],
  distance_m: number, speed_mps: number, zoom: number): CurveZoomState | null {
  const active = state && distance_m >= state.distance_m ? state : null
  const { approach_m, close_m } = approachDistances(speed_mps)
  let stage: CurveStage = 0
  let until_m = active?.until_m ?? 0
  for (const curve of curves) {
    const end = curve.end_m + AFTER_CURVE_M
    if (distance_m > end) continue
    const ahead = curve.start_m - distance_m
    if (ahead > approach_m) {
      // Curves are in riding order: nothing nearer follows. Bridge a short gap to this one.
      if (active && distance_m > until_m && ahead <= approach_m + HOLD_GAP_M) until_m = end
      break
    }
    stage = Math.max(stage, ahead <= close_m ? 2 : 1) as CurveStage
    until_m = Math.max(until_m, end)
  }
  if (active && distance_m <= until_m) return { ...active, stage: Math.max(active.stage, stage) as CurveStage, until_m, distance_m }
  if (stage === 0) return null
  return { stage, base: zoom, until_m, suspended: false, distance_m }
}

export const targetZoom = (state: CurveZoomState, maxZoom: number) => Math.min(maxZoom, state.base + state.stage)

export const CURVE_ZOOM_KEY = 'routeride.map.curveZoom'
/** On unless switched off; stored per browser like the colour scheme. */
export function storedCurveZoom(): boolean {
  try { return window.localStorage.getItem(CURVE_ZOOM_KEY) !== 'off' } catch { return true }
}
export function storeCurveZoom(on: boolean): boolean {
  try { window.localStorage.setItem(CURVE_ZOOM_KEY, on ? 'on' : 'off'); return true } catch { return false }
}
