import { useState } from 'react'
import { validAddress, type Connection } from '../features/trainerConnection'

/** Bluetooth or WLAN for the KICKR (#256). Only one of both is ever used for a ride. */
export default function TrainerConnection({ connection, address, disabled, persisted, onConnection, onAddress }: {
  connection: Connection; address: string; disabled: boolean; persisted: boolean
  onConnection: (connection: Connection) => void; onAddress: (address: string) => void
}) {
  const [text, setText] = useState(address)
  const [invalid, setInvalid] = useState(false)
  return <fieldset className="trainer-connection" disabled={disabled}>
    <legend>Verbindung zum Trainer</legend>
    {([['bluetooth', 'Bluetooth'], ['wifi', 'WLAN (KICKR CORE 2)']] as const).map(([value, label]) =>
      <label key={value} className="settings-toggle"><input type="radio" name="trainer-connection" value={value}
        checked={connection === value} onChange={() => onConnection(value)} /> {label}</label>)}
    {connection === 'wifi' && <form className="trainer-address" onSubmit={event => {
      event.preventDefault()
      const next = text.trim()
      const ok = next === '' || validAddress(next)
      setInvalid(!ok)
      if (ok) onAddress(next)
    }}>
      <label htmlFor="trainer-address">IP-Adresse des Trainers (nur nötig, wenn die Suche ihn nicht findet)</label>
      <div className="actions"><input id="trainer-address" value={text} inputMode="decimal" autoComplete="off" maxLength={15}
        placeholder="z. B. 192.168.1.20" aria-invalid={invalid} aria-describedby="trainer-address-hint"
        onChange={event => { setText(event.target.value); setInvalid(false) }} />
        <button type="submit">Trainer suchen</button></div>
      {invalid && <p role="alert">Bitte eine IP-Adresse wie 192.168.1.20 eingeben oder das Feld leeren.</p>}
      <p id="trainer-address-hint" className="hint">Leer: RouteRide sucht im Heimnetz. Die Adresse steht in der Wahoo-App bei den Netzwerkangaben des KICKR.
        WLAN ist mit einem echten KICKR erst auf einer kurzen Fahrt geprüft; Bluetooth bleibt der Standard.</p>
    </form>}
    {!persisted && <p role="status" className="hint">Gilt nur bis zum Neustart: Die Auswahl konnte nicht gespeichert werden.</p>}
  </fieldset>
}
