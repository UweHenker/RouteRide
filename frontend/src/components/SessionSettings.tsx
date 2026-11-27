import type { TrainingSettings } from '../api/settings'

export default function SessionSettings({ settings }: { settings: TrainingSettings }) {
  return <section aria-labelledby="session-settings-title" className="session-settings">
    <h3 id="session-settings-title">Verwendete Einstellungen dieser Einheit</h3>
    <p>Feste Werte aus Revision {settings.revision}; spätere Änderungen gelten erst für neue Einheiten.</p>
    <dl>
      <div><dt>Fahrergewicht</dt><dd>{settings.rider_mass_kg.toLocaleString('de-DE')} kg</dd></div>
      <div><dt>Fahrradgewicht</dt><dd>{settings.bike_mass_kg.toLocaleString('de-DE')} kg</dd></div>
      <div><dt>Gesamtmasse</dt><dd>{settings.total_mass_kg.toLocaleString('de-DE')} kg</dd></div>
      <div><dt>Rollwiderstand</dt><dd>{settings.crr.toLocaleString('de-DE', { maximumFractionDigits: 5 })}</dd></div>
      <div><dt>Steigungsfaktor</dt><dd>{settings.grade_factor.toLocaleString('de-DE')}</dd></div>
    </dl>
  </section>
}
