import { useState } from 'react'
import useLiveSession from '../features/useLiveSession'
import GPXImport from './GPXImport'
import TrainingPanel, { type TrainingCandidate } from './TrainingPanel'

export default function TrainingWorkspace() {
  const feed = useLiveSession()
  const [candidate, setCandidate] = useState<TrainingCandidate | null>(null)
  const active = !!feed.session && ['connecting', 'ready', 'running', 'paused'].includes(feed.session.state)
  return <>
    <GPXImport trainingActive={active} onSelectionChange={() => setCandidate(null)}
      onImported={(file, result) => setCandidate({ file, profile: result.profile })} />
    <TrainingPanel candidate={candidate} feed={feed} />
  </>
}
