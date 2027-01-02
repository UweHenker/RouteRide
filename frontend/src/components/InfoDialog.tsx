import FreiRadLogo from './FreiRadLogo'
import WindowDialog from './WindowDialog'
import { programVersion } from '../features/programVersion'

/** #274: what the app is called, which version runs and what it is for. The idea is the rider's own wording from #274. */
export default function InfoDialog({ onClose }: { onClose: () => void }) {
  return <WindowDialog title="Info" onClose={onClose}>
    <div className="info-dialog">
      <div className="info-brand"><FreiRadLogo large />
        <div><p className="info-name">FreiRad</p><p className="info-version">Version {programVersion}</p></div></div>
      <section aria-labelledby="info-idea">
        <h3 id="info-idea">Deine Strecken auf der Rolle.</h3>
        <p>Mit FreiRad kannst du eine echte Tour als GPX-Datei importieren und auf dem Smarttrainer nachfahren.
          Karte und Höhenprofil zeigen dir, wo du gerade bist und was vor dir liegt.
          Wenn die Originalaufzeichnung Zeitdaten enthält, kannst du deine Fahrt mit ihr vergleichen.
          So kannst du deine eigene 200er-Runde auch dann fahren, wenn du lieber drinnen bleibst.</p>
      </section>
    </div>
  </WindowDialog>
}
