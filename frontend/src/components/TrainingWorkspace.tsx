import { useCallback, useState } from 'react'
import type { RouteDetail } from '../api/library'
import RouteLibrary from './RouteLibrary'
import useLiveSession from '../features/useLiveSession'
import GPXImport from './GPXImport'
import TrainingPanel, { type TrainingCandidate } from './TrainingPanel'

export default function TrainingWorkspace() {
  const feed = useLiveSession()
  const [candidate, setCandidate] = useState<TrainingCandidate | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [revision, setRevision] = useState(0)
  const loaded = useCallback((detail: RouteDetail) => {
    setCandidate({ routeId: detail.route.id, profile: detail.profile, name: detail.route.name })
  }, [])
  const active = !!feed.session && ['connecting', 'ready', 'running', 'paused'].includes(feed.session.state)
  return <TrainingPanel candidate={candidate} feed={feed} importContent={autoImport => <>
    <GPXImport trainingActive={active} autoImport={autoImport} onSelectionChange={() => { setCandidate(null); setSelectedId(null) }}
      onSaved={() => setRevision(v => v + 1)}
      onImported={(file, result) => { setSelectedId(null); setCandidate({ file, profile: result.profile, name: result.name }) }} />
    <RouteLibrary revision={revision} selectedId={selectedId} trainingActive={active}
      activeId={active ? feed.session?.route_id ?? null : null}
      onChoose={id => { setCandidate(null); setSelectedId(id) }} onLoaded={loaded}
      onDeleted={id => { if (selectedId === id) { setSelectedId(null); setCandidate(null) } }} />
  </>} />
}
