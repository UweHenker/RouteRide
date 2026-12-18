import { useEffect, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { prepareTraining, prepareSavedTraining, trainingAction, trainingGear, configureGearbox, configureLoadMode, configureMockInputs, configureShiftMode,
  type MockInputs, type TrainingAction, type LoadMode, type GearSelection, type GearConfiguration, type ShiftMode, type TrainingSession } from '../api/sessions'
import type useLiveSession from './useLiveSession'
import { LIVE_TIMEOUT_MS } from '../api/live'
import { useAccess } from './accessContext'

export type TrainingCandidate = { profile: RouteProfileData; name?: string } & (
  { file: File; routeId?: never } | { routeId: string; file?: never }
)

export default function useTrainingController(candidate: TrainingCandidate | null, feed: ReturnType<typeof useLiveSession>, trainerId: string | null = null, firstTrainable = false) {
  const { canControl } = useAccess()
  const { session, stale: feedStale, receivedAt, publish, pauseFeed, resumeFeed } = feed
  const [now, setNow] = useState(() => performance.now())
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const commanding = useRef(false)
  const mutation = useRef<AbortController | null>(null)
  const stopRequest = useRef<AbortController | null>(null)
  const generation = useRef(0)
  const mounted = useRef(false)

  useEffect(() => {
    mounted.current = true
    const timer = setInterval(() => setNow(performance.now()), 500)
    return () => {
      mounted.current = false
      mutation.current?.abort(); stopRequest.current?.abort(); clearInterval(timer)
    }
  }, [])

  const localAge = receivedAt === null ? 0 : Math.max(0, now - receivedAt) / 1000
  const dataStale = feedStale || (receivedAt !== null && localAge * 1000 > LIVE_TIMEOUT_MS)
  const sampleAge = session?.sample_age_s === null || session?.sample_age_s === undefined
    ? null : session.sample_age_s + localAge
  const fresh = !dataStale && sampleAge !== null && session
    && sampleAge <= session.sample_timeout_s

  const options = candidate?.profile.segments.map(segment => ({
    segment, key: segment.track_index + ':' + segment.segment_index,
    trainable: segment.distance_m > 0 && segment.points.length >= 2
      && segment.points.every((p, i) => p.elevation_m !== null && p.grade_pct !== null
        && Math.abs(p.grade_pct) <= 100 && (i === 0 || !p.break_before)),
  })) ?? []
  const chosen = (firstTrainable ? undefined : options.find(o => o.key === selected)) ?? options.find(o => o.trainable)
  const active = session && !['finished', 'fault', 'disconnected'].includes(session.state)

  async function stop() {
    if (!session || stopRequest.current) return
    const controller = new AbortController()
    stopRequest.current = controller
    generation.current++
    setStopping(true); setError(null); pauseFeed()
    try {
      const state = await trainingAction(session.id, 'stop', controller.signal)
      if (mounted.current) publish(state)
      return state
    } catch (failure) {
      if (mounted.current) setError(failure instanceof Error ? failure.message : 'Stop fehlgeschlagen.')
    } finally {
      stopRequest.current = null
      if (mounted.current) { setStopping(false); if (!commanding.current) resumeFeed() }
    }
  }

  async function command(action?: TrainingAction, gear?: GearSelection, configuration?: GearConfiguration, mode?: LoadMode, inputs?: MockInputs, shiftMode?: ShiftMode) {
    if (action === 'stop') return stop()
    if ((!canControl && action !== 'pause') || commanding.current || stopRequest.current) return
    const preparing = !action && !gear && !configuration && !mode && !inputs && !shiftMode
    if (preparing && (!candidate || !chosen?.trainable)) return
    if (!preparing && !session) return
    commanding.current = true; pauseFeed()
    const controller = new AbortController()
    const currentGeneration = generation.current
    mutation.current = controller
    setBusy(true); setError(null)
    try {
      let state: TrainingSession
      if (shiftMode && session) state = await configureShiftMode(session.id, shiftMode, controller.signal)
      else if (inputs && session) state = await configureMockInputs(session.id, inputs, controller.signal)
      else if (mode && session) state = await configureLoadMode(session.id, mode, controller.signal)
      else if (gear && session) state = await trainingGear(session.id, gear, controller.signal)
      else if (configuration && session) state = await configureGearbox(session.id, configuration, controller.signal)
      else if (action && session) state = await trainingAction(session.id, action, controller.signal)
      else if (candidate!.file) state = await prepareTraining(candidate!.file, chosen!.segment.track_index,
        chosen!.segment.segment_index, controller.signal, ...(trainerId ? [trainerId] as const : [] as const))
      else state = await prepareSavedTraining(candidate!.routeId!, chosen!.segment.track_index,
        chosen!.segment.segment_index, controller.signal, ...(trainerId ? [trainerId] as const : [] as const))
      if (currentGeneration === generation.current) {
        if (mounted.current) publish(state)
        return state
      }
    } catch (failure) {
      if (mounted.current && currentGeneration === generation.current) {
        setError(failure instanceof Error ? failure.message : 'Training nicht erreichbar.')
      }
    } finally {
      commanding.current = false
      if (mutation.current === controller) mutation.current = null
      if (mounted.current) { setBusy(false); if (!stopRequest.current) resumeFeed() }
    }
  }

  return { session, canControl, busy: busy || stopping, stopping, dataStale, sampleAge, fresh, options, chosen, active, selected,
    setSelected, error, command }
}
