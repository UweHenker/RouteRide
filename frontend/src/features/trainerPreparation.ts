const messages = new Map([
  ['connection_failed', 'Die Bluetooth-Verbindung konnte nicht vorbereitet werden.'],
  ['ftms_link_failed', 'Bluetooth-Verbindung zum Trainer fehlgeschlagen. Prüfe, ob der KICKR eingeschaltet ist und keine andere App ihn belegt.'],
  ['ftms_link_timeout', 'Bluetooth konnte die Verbindung zum Trainer innerhalb des Zeitlimits nicht herstellen. Details stehen im Diagnosebericht.'],
  ['ftms_link_not_established', 'Bluetooth meldet nach der Suche keine aktive Verbindung zum Trainer.'],
  ['ftms_link_access_denied', 'Das Betriebssystem hat den Bluetooth-Zugriff auf den FTMS-Dienst verweigert.'],
  ['ftms_link_os_error', 'Das Betriebssystem hat beim Aufbau der Bluetooth-Verbindung einen Fehler gemeldet. Details stehen im Diagnosebericht.'],
  ['ftms_profile_missing', 'Der Trainer stellt das benötigte Bluetooth-FTMS-Profil für Messwerte und Steuerung nicht bereit.'],
  ['ftms_feature_read_failed', 'Die FTMS-Fähigkeiten des Trainers konnten nicht gelesen werden.'],
  ['ftms_feature_invalid', 'Der Trainer hat eine ungültige FTMS-Fähigkeitenmeldung geliefert. Details stehen im Diagnosebericht.'],
  ['ftms_target_power_unsupported', 'Der Trainer meldet keine FTMS-Sollleistungssteuerung für die virtuelle Schaltung.'],
  ['ftms_power_range_unavailable', 'Der FTMS-Leistungsbereich des Trainers fehlt oder konnte nicht gelesen werden.'],
  ['ftms_power_range_incompatible', 'Der gemeldete Leistungsbereich eignet sich nicht für die virtuelle Schaltung. Er muss bei 0 W beginnen und ein Raster von 1 bis 20 W bieten.'],
  ['ftms_simulation_unsupported', 'Der Trainer meldet keine FTMS-Streckensimulation.'],
  ['ftms_control_subscription_failed', 'Die FTMS-Bestätigungen der Trainersteuerung konnten nicht abonniert werden.'],
  ['ftms_data_subscription_failed', 'Der FTMS-Messwertempfang konnte nicht eingerichtet werden.'],
])

// #256: over WLAN the same steps fail for other reasons; codes without an own text use the one above.
const wifiMessages = new Map([
  ['connection_failed', 'Die WLAN-Verbindung zum Trainer konnte nicht vorbereitet werden.'],
  ['dircon_unreachable', 'Der Trainer ist im WLAN nicht erreichbar. Prüfe, ob er eingeschaltet und mit demselben Netz verbunden ist und ob sich seine IP-Adresse geändert hat.'],
  ['dircon_timeout', 'Der Trainer antwortet im WLAN nicht rechtzeitig. Beende andere Trainer-Apps und prüfe den WLAN-Empfang am Trainer.'],
  ['dircon_protocol', 'Das Gerät antwortet nicht wie ein KICKR mit WLAN-Steuerung. Prüfe die IP-Adresse und die Firmware in der Wahoo-App.'],
  ['ftms_profile_missing', 'Der Trainer stellt über WLAN die benötigten FTMS-Dienste für Messwerte und Steuerung nicht bereit. Firmware in der Wahoo-App prüfen.'],
])

export function trainerPreparationMessage(reason: string | undefined, source?: string) {
  if (!reason) return undefined
  return (source === 'wifi_gear' ? wifiMessages.get(reason) : undefined) ?? messages.get(reason)
}
