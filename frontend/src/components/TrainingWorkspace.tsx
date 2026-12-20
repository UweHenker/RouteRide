import { useCallback, useEffect, useRef, useState } from 'react'
import { loadRoute, type RouteDetail } from '../api/library'
import { lastRideResume, type ResumePoint } from '../api/history'
import RouteLibrary from './RouteLibrary'
import useLiveSession from '../features/useLiveSession'
import GPXImport from './GPXImport'
import TrainingPanel, { type TrainingCandidate } from './TrainingPanel'

/** ADR 0048: "Letzte Fahrt fortsetzen" in the main menu. */
export interface ResumeControl { point: ResumePoint | null; busy: boolean; error: string | null; onContinue: () => void }

export default function TrainingWorkspace() {
  const feed = useLiveSession()
  const [candidate, setCandidate] = useState<TrainingCandidate | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [revision, setRevision] = useState(0)
  const [resume, setResume] = useState<ResumePoint | null>(null)
  const [resuming, setResuming] = useState(false)
  const [resumeError, setResumeError] = useState<string | null>(null)
  const resumeRequest = useRef<AbortController | null>(null)
  const loaded = useCallback((detail: RouteDetail) => {
    setCandidate({ routeId: detail.route.id, profile: detail.profile, name: detail.route.name })
  }, [])
  const active = !!feed.session && ['connecting', 'ready', 'running', 'paused'].includes(feed.session.state)
  // Re-read after every ride that ends here; while riding there is nothing to continue.
  const rideKey = feed.session ? feed.session.id + ':' + feed.session.state : String(feed.session)
  const loading = feed.session === undefined
  useEffect(() => {
    if (active || loading) return
    const controller = new AbortController()
    void lastRideResume(controller.signal).then(point => {
      if (!controller.signal.aborted) setResume(point)
    }).catch(() => { if (!controller.signal.aborted) setResume(null) })
    return () => controller.abort()
  }, [active, rideKey, loading])
  useEffect(() => () => resumeRequest.current?.abort(), [])

  async function continueLastRide() {
    if (!resume || resumeRequest.current) return
    const point = resume, controller = new AbortController()
    resumeRequest.current = controller; setResuming(true); setResumeError(null)
    try {
      const detail = await loadRoute(point.route_id, controller.signal)
      if (controller.signal.aborted) return
      setSelectedId(null)
      setCandidate({ routeId: detail.route.id, profile: detail.profile, name: detail.route.name,
        resume: { trackIndex: point.track_index, segmentIndex: point.segment_index, startOffsetM: point.position_m } })
    } catch (failure) {
      if (!controller.signal.aborted) setResumeError(failure instanceof Error ? failure.message : 'Strecke der letzten Fahrt nicht verfügbar.')
    } finally {
      if (resumeRequest.current === controller) resumeRequest.current = null
      if (!controller.signal.aborted) setResuming(false)
    }
  }

  return <TrainingPanel candidate={candidate} feed={feed}
    resume={{ point: resume, busy: resuming, error: resumeError, onContinue: () => { void continueLastRide() } }}
    importContent={<>
    <GPXImport trainingActive={active} autoImport onSelectionChange={() => { setCandidate(null); setSelectedId(null) }}
      onSaved={() => setRevision(v => v + 1)}
      onImported={(file, result) => { setSelectedId(null); setCandidate({ file, profile: result.profile, name: result.name }) }} />
    <RouteLibrary revision={revision} selectedId={selectedId} trainingActive={active}
      activeId={active ? feed.session?.route_id ?? null : null}
      onChoose={id => { setCandidate(null); setSelectedId(id) }} onLoaded={loaded}
      onDeleted={id => { if (selectedId === id) { setSelectedId(null); setCandidate(null) } }} />
  </>} />
}
