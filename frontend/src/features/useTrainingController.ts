import { useEffect, useRef, useState } from 'react'
import type { RouteProfileData } from '../api/routes'
import { prepareSimulation, prepareTraining, prepareSavedTraining, trainingAction,
  type SimulationSpeed, type TrainingAction, type TrainingSession } from '../api/sessions'
import type useLiveSession from './useLiveSession'
import { LIVE_TIMEOUT_MS } from '../api/live'

/** ADR 0048: continue the last ride at this position of the given segment. */
export interface TrainingResume { trackIndex: number; segmentIndex: number; startOffsetM: number }
export type TrainingCandidate = { profile: RouteProfileData; name?: string } & (
  { file: File; routeId?: never; resume?: never } | { routeId: string; file?: never; resume?: TrainingResume }
)

export default function useTrainingController(candidate: TrainingCandidate | null, feed: ReturnType<typeof useLiveSession>, trainerId: string | null = null) {
  const { session, stale: feedStale, receivedAt, publish, pauseFeed, resumeFeed } = feed
  const [now, setNow] = useState(() => performance.now())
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
  // No segment choice in the UI: the longest trainable segment is ridden, a continued ride
  // stays on the segment of the last ride (ADR 0048).
  const resume = candidate?.resume
  const chosen = resume
    ? options.find(o => o.trainable && o.segment.track_index === resume.trackIndex
      && o.segment.segment_index === resume.segmentIndex)
    : options.filter(o => o.trainable)
      .reduce<typeof options[number] | undefined>((best, o) => !best || o.segment.distance_m > best.segment.distance_m ? o : best, undefined)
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

  /** Without action: prepare a ride; with `simulationSpeed` a simulation without trainer (#216). */
  async function command(action?: TrainingAction, simulationSpeed?: SimulationSpeed) {
    if (action === 'stop') return stop()
    if (commanding.current || stopRequest.current) return
    const preparing = !action
    if (preparing && (!candidate || !chosen?.trainable)) return
    if (!preparing && !session) return
    commanding.current = true; pauseFeed()
    const controller = new AbortController()
    const currentGeneration = generation.current
    mutation.current = controller
    setBusy(true); setError(null)
    try {
      let state: TrainingSession
      if (action && session) state = await trainingAction(session.id, action, controller.signal)
      else if (simulationSpeed !== undefined) state = await prepareSimulation(candidate!.file ? { file: candidate!.file }
        : { routeId: candidate!.routeId!, startOffsetM: candidate!.resume?.startOffsetM },
      chosen!.segment.track_index, chosen!.segment.segment_index, simulationSpeed, controller.signal)
      else if (candidate!.file) state = await prepareTraining(candidate!.file, chosen!.segment.track_index,
        chosen!.segment.segment_index, controller.signal, ...(trainerId ? [trainerId] as const : [] as const))
      else if (candidate!.resume) state = await prepareSavedTraining(candidate!.routeId!, chosen!.segment.track_index,
        chosen!.segment.segment_index, controller.signal, trainerId ?? undefined, candidate!.resume.startOffsetM)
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

  return { session, busy: busy || stopping, stopping, dataStale, sampleAge, fresh, options, chosen, active, error, command }
}
