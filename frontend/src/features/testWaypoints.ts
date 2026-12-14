import type { TrainingSession } from '../api/sessions'

export const waypoints = [
  { at: 0, text: 'Jetzt gleichmäßig antreten. Gang 4, etwa 60 bis 80 U/min.' },
  { at: 100, text: 'Jetzt Ebene prüfen: Gang und Kadenz halten und Last beobachten.' },
  { at: 350, text: 'Jetzt Anstieg prüfen: etwa +2 %. Gang und Kadenz halten.' },
  { at: 450, text: 'Jetzt zwei Gänge hochschalten. Kadenz halten und Lastaufbau abwarten.' },
  { at: 520, text: 'Jetzt zwei Gänge herunterschalten. Kadenz halten und Last vergleichen.' },
  { at: 950, text: 'Jetzt Gefälle prüfen: etwa −2 %. Die Last sollte zurückgehen.' },
  { at: 1050, text: 'Jetzt kurz aufhören zu treten und ausrollen lassen. Danach wieder gleichmäßig treten.' },
  { at: 1250, text: 'Jetzt Pause drücken. Einige Sekunden warten, dann ausdrücklich Fortsetzen drücken.' },
  { at: 1400, text: 'Jetzt Stop drücken. Die Testdateien werden automatisch abgeschlossen.' },
]
const ranges: Record<number, [number, number]> = {
  2: [100, 300], 3: [350, 450], 4: [520, 600], 5: [950, 1050],
  6: [1050, 1200], 7: [1250, 1400], 9: [1400, 1501],
}
export function waypointGate(step: number, session: TrainingSession | null | undefined, stale: boolean, matches: boolean) {
  const range = ranges[step]
  if (!range) return { enabled: true, text: '' }
  if (!session || !matches) return { enabled: false, text: 'Andere Strecke: Für diese Wegpunkte zuerst die integrierte 1,5-km-Teststrecke laden und vorbereiten.' }
  if (stale) return { enabled: false, text: 'Position nicht aktuell. Keine neue Testaufgabe ausführen; Verbindung und Messwerte prüfen.' }
  if (session.state === 'fault') return { enabled: false, text: 'Trainerfehler. Erst die Verbindung ausdrücklich neu vorbereiten.' }
  if (step === 9 && session.state === 'finished' && session.distance_m >= range[0]) return { enabled: true, text: 'Stop nach dem Wegpunkt bestätigt. Ergebnis prüfen.' }
  if (session.state === 'finished') return { enabled: false, text: 'Fahrt beendet. Offene Aufgaben wurden nicht bestätigt; bei Bedarf als übersprungen markieren.' }
  if (session.distance_m < range[0]) return { enabled: false, text: `Noch ${Math.ceil(range[0] - session.distance_m)} m bis zur Aufgabe bei ${range[0]} m. Gleichmäßig weiterfahren.` }
  if (session.distance_m >= range[1] && step !== 7) return { enabled: false, text: 'Dieser Testabschnitt ist bereits vorbei. Als übersprungen markieren; kein nachträgliches Testergebnis bestätigen.' }
  return { enabled: session.state === 'running' || step === 7 && session.state === 'paused', text: `Wegpunkt erreicht: Aufgabe bei ${range[0]} m jetzt ausführen und danach die Beobachtung bestätigen.` }
}
export function positionPrompt(session: TrainingSession | null | undefined, stale: boolean, matches: boolean) {
  if (!session || !matches) return null
  if (stale) return 'Position nicht aktuell – keine neue Aufgabe ausführen.'
  if (session.state === 'paused') return 'Die Fahrt ist pausiert. Kurz treten für frische Messwerte. Nur mit Fortsetzen weiterfahren.'
  if (session.state !== 'running') return null
  const index = waypoints.reduce((last, w, i) => session.distance_m >= w.at ? i : last, -1)
  const point = waypoints[Math.max(0, index)]
  const next = waypoints[index + 1]
  return `${point.text}${next ? ` Nächste Meldung bei ${next.at} m (noch ${Math.max(0, Math.ceil(next.at - session.distance_m))} m).` : ''}`
}

export function pendingWaypoint(session: TrainingSession | null | undefined, acknowledged: number[]) {
  if (!session) return null
  const index = waypoints.findIndex((w, i) => session.distance_m >= w.at && !acknowledged.includes(i))
  if (index < 0) return null
  const next = waypoints[index + 1]
  return { index, ...waypoints[index], missed: !!next && session.distance_m >= next.at }
}
