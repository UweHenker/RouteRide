import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import AccessGate from './components/AccessGate'
import PhoneRemote from './components/PhoneRemote'
import './style.css'

createRoot(document.getElementById('root')!).render(<StrictMode>
  <main className="phone-shell">
    <header><h1>RouteRide</h1><p>Fernsteuerung</p></header>
    <AccessGate><PhoneRemote /></AccessGate>
    <details className="remote-help"><summary>Einrichtung & Verbindung</summary>
      <p>In Safari über Teilen → Zum Home-Bildschirm als Web-App hinzufügen.</p>
      <p>iPhone und PC müssen im selben Hausnetz sein. RouteRide am PC im HTTPS-LAN-Modus starten.</p>
      <p>Bei Bildschirmsperre oder Funkverlust kann die Fahrt weiterlaufen. Nach Rückkehr aktuelle Verbindung und Steuerberechtigung prüfen; es wird nichts automatisch fortgesetzt.</p>
      <a href="/">PC-Ansicht öffnen</a>
    </details>
  </main>
</StrictMode>)
