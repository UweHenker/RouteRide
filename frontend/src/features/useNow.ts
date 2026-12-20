import { useEffect, useState } from 'react'

/** #189: the wall clock for the arrival time, refreshed in a fixed interval so rendering stays pure. */
export const NOW_REFRESH_MS = 5000

export default function useNow(intervalMs = NOW_REFRESH_MS): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(timer)
  }, [intervalMs])
  return now
}
