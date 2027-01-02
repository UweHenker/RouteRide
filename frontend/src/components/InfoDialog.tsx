import RandoLogo from './RandoLogo'
import WindowDialog from './WindowDialog'
import { programVersion } from '../features/programVersion'

/** #274: what the app is called, which version runs and what it is for. The texts are the rider's own wording. */
export default function InfoDialog({ onClose }: { onClose: () => void }) {
  return <WindowDialog title="Info" onClose={onClose}>
    <div className="info-dialog">
      <div className="info-brand"><RandoLogo large />
        <div><p className="info-name">Rando</p><p className="info-version">Version {programVersion}</p></div></div>
      <section aria-labelledby="info-idea">
        <h3 id="info-idea">Deine Strecken auf der Rolle.</h3>
        <p>Mit Rando kannst du eine echte Tour als GPX-Datei importieren und auf dem Smarttrainer nachfahren.
          Karte und Höhenprofil zeigen dir, wo du gerade bist und was vor dir liegt.
          Wenn die Originalaufzeichnung Zeitdaten enthält, kannst du deine Fahrt mit ihr vergleichen.
          So kannst du deine eigene 200er-Runde auch dann fahren, wenn du lieber drinnen bleibst.</p>
      </section>
      <section aria-labelledby="info-origin">
        <h3 id="info-origin">Woher der Name kommt</h3>
        <p><strong>Rando</strong>, gesprochen <strong>„Ran-do“</strong>, ist die französische Kurzform von <em lang="fr">randonnée</em>.
          Das Wort bezeichnet einen längeren Ausflug oder eine Tour, zu Fuß oder mit dem Rad.
          Im Langstreckenradsport steckt dieselbe Wortfamilie in <em lang="fr">Randonneur</em>.
          So heißen auch die Radfahrer, die bei Brevets lange Strecken innerhalb eines Zeitlimits zurücklegen.</p>
      </section>
    </div>
  </WindowDialog>
}
