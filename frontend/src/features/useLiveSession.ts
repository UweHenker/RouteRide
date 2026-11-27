import { useCallback, useEffect, useRef, useState } from 'react'
import { currentSession, type TrainingSession } from '../api/sessions'
import { subscribeLive } from '../api/live'

export default function useLiveSession() {
  const [session, setSession] = useState<TrainingSession | null | undefined>(undefined)
  const [stale, setStale] = useState(false)
  const [receivedAt, setReceivedAt] = useState<number | null>(null)
  const generation = useRef(0)
  const stop = useRef<(() => void) | null>(null)
  const request = useRef<AbortController | null>(null)
  const publish = useCallback((state: TrainingSession | null) => {
    setSession(state); setStale(false); setReceivedAt(performance.now())
  }, [])
  const pauseFeed = useCallback(() => {
    generation.current++; stop.current?.(); stop.current = null; request.current?.abort()
  }, [])
  const resumeFeed = useCallback(() => {
    pauseFeed()
    const version = generation.current
    stop.current = subscribeLive(state => {
      if (version === generation.current) publish(state)
    }, () => { if (version === generation.current) setStale(true) })
  }, [pauseFeed, publish])
  useEffect(() => {
    pauseFeed()
    const version = generation.current
    const controller = new AbortController()
    request.current = controller
    // Bootstrap for an immediate empty/restored state. A stream frame always wins.
    let streamArrived = false
    stop.current = subscribeLive(state => {
      streamArrived = true
      if (version === generation.current) publish(state)
    }, () => { if (version === generation.current) setStale(true) })
    void currentSession(controller.signal).then(state => {
      if (!controller.signal.aborted && version === generation.current && !streamArrived) publish(state)
    }).catch(() => {
      if (!controller.signal.aborted && version === generation.current && !streamArrived) setStale(true)
    })
    return pauseFeed
  }, [pauseFeed, publish])
  return { session, stale, receivedAt, publish, pauseFeed, resumeFeed }
}
