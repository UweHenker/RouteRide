import type { TrainingSession } from '../api/sessions'

export interface StartContext {
  session: TrainingSession | null | undefined
  canControl: boolean; busy: boolean; exiting: boolean; dataStale: boolean; fresh: boolean
}
export function startPermission(c: StartContext) {
  if (!c.canControl) return { enabled: false, title: 'Dieser Browser darf nicht steuern.', instruction: 'Übernimm zuerst die Steuerung im Browserzugriff.' }
  if (c.exiting) return { enabled: false, title: 'RouteRide wird beendet.', instruction: 'Warte auf den Abschluss.' }
  if (c.busy) return { enabled: false, title: 'Eine Aktion wird ausgeführt.', instruction: 'Warte, bis Verbindung oder Trainerbefehl abgeschlossen sind.' }
  if (c.dataStale || c.session === undefined) return { enabled: false, title: 'Der aktuelle Trainingszustand fehlt.', instruction: 'Prüfe, ob das Backend läuft. Bei einer laufenden Fahrt nicht weiter treten, wenn der Zustand unklar ist.' }
  if (!c.session) return { enabled: false, title: 'Noch keine Fahrt vorbereitet.', instruction: 'Lade eine Strecke, wähle rechts unten den Trainer und klicke Training vorbereiten.' }
  if (c.session.state === 'running') return { enabled: false, title: 'Die Fahrt läuft bereits.', instruction: 'Der Startpfeil ist jetzt absichtlich grau. Verwende Pause oder Stop, wenn Du anhalten möchtest.' }
  if (!['ready', 'paused'].includes(c.session.state)) return { enabled: false, title: c.session.state === 'connecting' ? 'Trainer wird verbunden.' : 'Diese Fahrt ist beendet oder im Fehlerzustand.', instruction: 'Warte auf die Verbindung oder bereite eine neue Fahrt vor. Die gespeicherten Testdateien bleiben erhalten.' }
  if (!c.fresh) return { enabled: false, title: 'Messwerte fehlen oder sind zu alt.', instruction: 'Tritt kurz und gleichmäßig, bis aktuelle Watt- und Kadenzwerte erscheinen. 0 ist gültig; Unbekannt bedeutet fehlend.' }
  if (c.session.power_w === null) return { enabled: false, title: 'Der Leistungswert fehlt.', instruction: 'Tritt kurz. Warte, bis ein aktueller Wattwert angezeigt wird.' }
  if (!c.session.telemetry_ready) return { enabled: false, title: 'Ein benötigter Messwert fehlt.', instruction: 'Warte auf aktuelle Leistungs- und Kadenzwerte. Auch gemeldete 0 U/min sind gültig. Prüfe bei anhaltendem Fehler die Trainerverbindung.' }
  return { enabled: true, title: c.session.state === 'paused' ? 'Fortsetzen ist möglich.' : 'Start ist möglich.', instruction: 'Klicke den grünen Pfeil oder die große Taste hier im Assistenten. Der Trainer beginnt mit null Last.' }
}
