import type { TrainerChoice } from '../api/trainers'

/** How RouteRide reaches the KICKR (#256, ADR 0061); stored per browser like the colour scheme. */
export type Connection = 'bluetooth' | 'wifi'
export const CONNECTION_KEY = 'routeride.trainer.connection'
export const ADDRESS_KEY = 'routeride.trainer.wifiAddress'

function read(key: string): string | null {
  try { return window.localStorage.getItem(key) } catch { return null }
}
function write(key: string, value: string): boolean {
  try { window.localStorage.setItem(key, value); return true } catch { return false }
}

/** IPv4 address in its usual form; whether it belongs to the home network is checked by the backend. */
export function validAddress(value: string): boolean {
  const parts = value.split('.')
  return parts.length === 4 && parts.every(part => /^\d{1,3}$/.test(part) && Number(part) <= 255 && String(Number(part)) === part)
}

export const storedConnection = (): Connection => read(CONNECTION_KEY) === 'wifi' ? 'wifi' : 'bluetooth'
export const storeConnection = (connection: Connection) => write(CONNECTION_KEY, connection)
/** Address typed by the rider; empty: search the network. */
export function storedAddress(): string {
  const value = read(ADDRESS_KEY) ?? ''
  return validAddress(value) ? value : ''
}
export const storeAddress = (address: string) => write(ADDRESS_KEY, address)

const plain = (name: string) => name.toLowerCase().replace(/[^a-z0-9]/g, '')

/** The trainer to prepare without a question. Over WLAN the name may be written differently
 * ("KICKR-CORE-809F"), and a single trainer in the own network is the right one. */
export function matchingTrainers(devices: TrainerChoice[], preferred: string | null, mode: TrainerChoice['kind']): TrainerChoice[] {
  if (!preferred || mode === 'ble_test') return devices
  if (mode !== 'wifi_gear') return devices.filter(device => device.name === preferred)
  const named = devices.filter(device => plain(device.name) === plain(preferred))
  return named.length ? named : devices
}

/** A sleeping trainer is silent on Bluetooth and WLAN; another app can also occupy it. */
export const WAKE_HINT = 'Kurz antreten, damit der Trainer aufwacht, die Wahoo-App und andere Trainer-Apps schließen und erneut suchen.'

export function searchFailure(found: number, name: string, mode: TrainerChoice['kind']): string {
  if (found > 0) return mode === 'wifi_gear' ? 'Mehrere Trainer im WLAN gefunden. Bitte den Trainer wählen.'
    : `Mehrere Geräte heißen ${name}. Bitte den Trainer manuell wählen.`
  return mode === 'wifi_gear'
    ? `${name} im WLAN nicht gefunden. ${WAKE_HINT} Bleibt er unauffindbar, seine IP-Adresse aus der Wahoo-App unter Einstellungen → Trainer eintragen.`
    : `${name} nicht gefunden. ${WAKE_HINT}`
}

/** #256: reasons with which a running WLAN ride ends when the link to the trainer breaks. */
const LINK_LOST = new Set(['connection_lost', 'telemetry_lost'])
export const WIFI_LINK_LOST_MESSAGE = 'WLAN-Verbindung zum Trainer unterbrochen. Nicht weitertreten: Der Trainer kann die letzte Last halten, bis er wieder verbunden oder ausgeschaltet ist.'

/** A WLAN ride that lost its trainer, and the resume point of exactly this ride, if there is one.
 * Reconnecting is always the rider's explicit choice; nothing reconnects or resumes by itself. */
export function wifiReconnect(session: { id: string; state: string; reason: string; trainer_type: string } | null | undefined,
  point: { history_id: string } | null | undefined): { lost: boolean; resumable: boolean } {
  const lost = !!session && session.state === 'fault' && session.trainer_type === 'wifi_gear' && LINK_LOST.has(session.reason)
  return { lost, resumable: lost && !!point && point.history_id === session.id }
}
