// ADR 0041: no permanent "backend reachable" line. The backend is checked at start and then
// periodically; an outage is reported only after several missed checks, not on a short hiccup.
export const HEALTH_TIMEOUT_MS = 5_000
export const HEALTH_INTERVAL_MS = 5_000
export const MISSED_CHECKS_FOR_OUTAGE = 2
// TrainingPanel announces a deliberate "Anwendung beenden"; afterwards no outage is reported.
export const APPLICATION_EXITED_EVENT = 'routeride-application-exited'
