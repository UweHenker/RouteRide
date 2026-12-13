import { useEffect, useRef, useState } from 'react'
import type { TrainingAction, TrainingSession } from '../api/sessions'
import { guideRequest, type GuideStatus } from '../api/testGuide'
import type { startPermission } from '../features/startPermission'

const steps = [
  ['Strecke und Trainer vorbereiten', 'Lade die integrierte Teststrecke. Wähle rechts unten Virtuelle Schaltung mit Trainerlast. Warte auf die Suche und klicke Training vorbereiten.', 'Bereit, aktuelle Leistung und Kadenz. Kurz treten, falls Unbekannt angezeigt wird.'],
  ['Fahrt starten', 'Stelle Gang 4 ein. Klicke Start. Tritt danach mit etwa 60 bis 80 U/min gleichmäßig.', 'Die Fahrt läuft. Der Sollwert beginnt bei 0 W und steigt langsam.'],
  ['Ebene prüfen', 'Fahre auf der Ebene gleichmäßig. Lies Modellbedarf, bestätigten Sollwert und gemessene Leistung ab. Notiere Deine Beobachtung mit den Tasten unten.', 'Eine niedrige Last auf der Ebene. Die drei Leistungsangaben müssen nicht identisch sein.'],
  ['Anstieg prüfen', 'Fahre weiter, bis die Anzeige etwa +2 % zeigt (ab ungefähr 300 m). Halte Gang und Kadenz möglichst gleich.', 'Der Modellbedarf steigt. Die bestätigte Last soll unterhalb der Testgrenzen ebenfalls steigen.'],
  ['Gänge vergleichen', 'Schalte am Anstieg einen oder zwei Gänge hoch, warte den Lastaufbau ab und schalte wieder herunter. Bleibe bei ungefähr gleicher Kadenz.', 'Höhere Übersetzung bedeutet höheren Modellbedarf. Bei 100 W oder 10 Nm ist der Effekt begrenzt.'],
  ['Gefälle prüfen', 'Fahre über die nächste Ebene bis zum Gefälle von etwa -2 % (ab ungefähr 900 m).', 'Die Last geht zurück, bei negativer gesamter Straßenkraft auf 0 W. Der Trainer treibt das Rad nicht an.'],
  ['Ausrollen prüfen', 'Höre bei niedriger Last kurz auf zu treten. Beobachte 0 U/min und den Hinweis Ausrollen. Tritt anschließend wieder gleichmäßig.', 'Die Fahrt bleibt laufend. Im ERG-Test ist der Sollwert unter 20 U/min null. Bergab darf die virtuelle Geschwindigkeit steigen.'],
  ['Pause prüfen', 'Klicke Pause. Lass einige Sekunden vergehen und tritt kurz weiter, um frische Messwerte zu erhalten.', 'Die Fahrt bleibt pausiert. Frische Daten allein dürfen sie nicht fortsetzen.'],
  ['Fortsetzen prüfen', 'Wenn die Freigabe unten grün ist, klicke Fortsetzen. Auch frische 0 W und 0 U/min sind gültig.', 'Der Start erfolgt erneut bei 0 W. Die Last steigt begrenzt an.'],
  ['Fahrt beenden', 'Klicke Stop. Bei unerwartet hoher Last oder unbestätigtem Stop tritt nicht weiter und schalte den Trainer bei Bedarf aus.', 'Die Fahrt ist beendet. Der Testbericht und die Messwerte werden automatisch gesichert.'],
  ['Dateien prüfen', 'Unten steht der tatsächliche Speicherort auf dem Trainer-PC. Sende die ZIP-Datei für die Auswertung. Mit Problem notieren kannst Du eine auffällige Beobachtung markieren.', 'Diagnose, Testablauf, Messwerte, Trainingszustand und nach einer gestarteten beendeten Fahrt auch die Historien-CSV.'],
]

export default function GuidedTrainerTest({ session, permission, canControl, busy, canPrepare, sampleAge, onPrepare, onRoute, onAction, onGear }: {
  session: TrainingSession | null | undefined
  permission: ReturnType<typeof startPermission>; canControl: boolean; busy: boolean; canPrepare: boolean
  sampleAge: number | null; onPrepare: () => void; onRoute?: () => Promise<void>
  onAction: (action: TrainingAction) => void; onGear: (number: number) => void
}) {
  const [shown, setShown] = useState(true)
  const [status, setStatus] = useState<GuideStatus | null>(null)
  const [saving, setSaving] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  const monitoring = !!status?.active
  useEffect(() => {
    if (!monitoring || !shown) return
    const controller = new AbortController()
    const timer = setInterval(() => {
      if (request.current) return
      void guideRequest('', controller.signal).then(setStatus).catch(() => {
        if (!controller.signal.aborted) setFailure('Speicherstatus nicht erreichbar. Backend prüfen.')
      })
    }, 2000)
    return () => { controller.abort(); clearInterval(timer) }
  }, [monitoring, shown])
  async function save(action: 'start' | 'observation' | 'finish', result = 'ok') {
    if (!canControl || request.current) return
    const controller = new AbortController(); request.current = controller
    setSaving(true); setFailure(null)
    try {
      if (action === 'start') {
        const existing = await guideRequest('', controller.signal)
        if (existing.active) { setStatus(existing); return }
      }
      const body = action === 'start' ? { version: /^\d+\.\d+\.\d+$/.test(import.meta.env.VITE_ROUTERIDE_VERSION || '') ? import.meta.env.VITE_ROUTERIDE_VERSION : 'Entwicklung' }
        : { step: status?.step ?? 0, result }
      const next = await guideRequest(action, controller.signal, body)
      if (!controller.signal.aborted) setStatus(next)
    } catch (e) { if (!controller.signal.aborted) setFailure(e instanceof Error ? e.message : 'Speichern fehlgeschlagen.') }
    finally { if (!controller.signal.aborted) setSaving(false); if (request.current === controller) request.current = null }
  }
  const step = status?.step ?? 0
  const description = steps[step]
  const phaseFits = step === 0 ? session?.state === 'ready' && permission.enabled
    : step === 1 || step === 8 ? session?.state === 'running'
      : step === 7 ? session?.state === 'paused'
        : step === 9 ? !!session && ['finished','fault'].includes(session.state) : true
  return <section className="guided-test" aria-label="Geführter Trainertest">
    <div className="guided-test-heading"><h2>Dein geführter Trainertest</h2><button onClick={() => setShown(v => !v)}>{shown ? 'Anleitung einklappen' : 'Anleitung anzeigen'}</button></div>
    {shown && <>
      <div className={'start-permission ' + (permission.enabled ? 'start-ready' : '')}>
        <strong aria-live="polite">Grüner Pfeil: {permission.title}</strong><p>{permission.instruction}</p>
        <p>Messwertalter: {sampleAge === null ? 'noch kein Messwert' : sampleAge.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' Sekunden'}. Leistung: {session?.power_w ?? 'Unbekannt'} W. Kadenz: {session?.cadence_rpm ?? 'Unbekannt'} U/min. Steigung: {session?.grade_pct?.toLocaleString('de-DE', { maximumFractionDigits: 1 }) ?? 'Unbekannt'} %. Distanz: {((session?.distance_m ?? 0) / 1000).toLocaleString('de-DE', { maximumFractionDigits: 2 })} km.</p>
      </div>
      <div className="test-main-actions">
        <button disabled={!permission.enabled} onClick={() => onAction(session?.state === 'paused' ? 'resume' : 'start')}>{session?.state === 'paused' ? 'Fahrt fortsetzen' : 'Fahrt starten'}</button>
        <button disabled={!canControl || busy || session?.state !== 'running'} onClick={() => onAction('pause')}>Fahrt pausieren</button>
        <button disabled={!canControl || !session || !['connecting','ready','running','paused'].includes(session.state)} onClick={() => onAction('stop')}>Fahrt sofort beenden</button>
      </div>
      {!status && <><p>Ich führe Dich durch den Test und sichere die Dateien automatisch im Downloadordner des Trainer-PCs. Es werden keine Dateien hochgeladen. Die Vorbereitung startet die Rolle nicht.</p><button disabled={!canControl || saving} onClick={() => { void save('start') }}>Testführung beginnen oder fortsetzen</button></>}
      {status && <>
        <p className="test-step-counter">Schritt {step + 1} von {steps.length}</p><h3>{description[0]}</h3><p className="test-instruction">{description[1]}</p><p><strong>Das erwarten wir:</strong> {description[2]}</p>
        {session && !['ble_gear', 'ble_simulation'].includes(session.trainer_type) && <p className="test-warning">Diese Quelle steuert keine reale Trainerlast. Mock und Bluetooth-Testtrainer prüfen nur Software. Wähle für den KICKR-Test Virtuelle Schaltung mit Trainerlast.</p>}
        <div className="test-large-actions">
          {step === 0 && <><button disabled={!canControl || busy || saving || !!session && ['connecting','ready','running','paused'].includes(session.state) || !onRoute} onClick={() => { if (onRoute) void onRoute().catch(e => setFailure(String(e))) }}>Integrierte Teststrecke laden</button><button disabled={!canPrepare} onClick={onPrepare}>Fahrt für den Test vorbereiten</button></>}
          {step === 1 && <button disabled={!canControl || busy || !session || !['ready','running'].includes(session.state)} onClick={() => onGear(4)}>Gang 4 einstellen</button>}
          {[1,8].includes(step) && <button disabled={!permission.enabled} onClick={() => onAction(session?.state === 'paused' ? 'resume' : 'start')}>{session?.state === 'paused' ? 'Jetzt Fortsetzen' : 'Jetzt Start drücken'}</button>}
          {step === 7 && <button disabled={!canControl || busy || session?.state !== 'running'} onClick={() => onAction('pause')}>Jetzt Pause drücken</button>}
          {session && ['ready','running','paused','connecting'].includes(session.state) && <button disabled={!canControl} onClick={() => onAction('stop')}>Stop / Testfahrt beenden</button>}
        </div>
        <div className="test-observations"><button disabled={!canControl || saving || !!status.error || !phaseFits} onClick={() => { void save('observation') }}>Beobachtung passt – weiter</button><button disabled={!canControl || saving || !!status.error} onClick={() => { void save('observation', 'problem') }}>Problem notieren – weiter</button></div>
        <button disabled={!canControl || saving} onClick={() => { void save('finish') }}>Testdateien jetzt abschließen</button>
        {!status.active && <button disabled={!canControl || saving} onClick={() => { void save('start') }}>Neuen Test aufzeichnen</button>}
        {!status.active && <p>Die Aufzeichnung ist beendet. Die Fahrt wird durch den Abschluss der Dateien nicht automatisch gestoppt. Verwende bei Bedarf Stop.</p>}
        <p><strong>Speicherordner auf dem Trainer-PC:</strong><br/><span className="test-save-path">{status.folder ?? 'Noch nicht angelegt'}</span></p>
        {status.archive && <p><strong>ZIP für die Auswertung:</strong><br/><span className="test-save-path">{status.archive}</span></p>}
        <p>{status.saved_at ? 'Zuletzt gesichert: ' + new Date(status.saved_at).toLocaleTimeString('de-DE') : 'Noch keine erfolgreiche Sicherung.'}</p>
        <ul>{status.files.map(file => <li key={file}>{file}</li>)}</ul>
        {status.error && <p role="alert">{status.error}</p>}
      </>}
      {failure && <p role="alert">{failure}</p>}
    </>}
  </section>
}
