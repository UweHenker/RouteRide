import { useEffect, useRef, useState, type FormEvent } from 'react'
import { settingBounds, settingsRequest, validSettings, type TrainingSettings as Settings } from '../api/settings'
import { useAccess } from '../features/accessContext'

const labels = { rider_mass_kg: 'Fahrergewicht (kg)', bike_mass_kg: 'Fahrradgewicht (kg)',
  crr: 'Rollwiderstand Crr', grade_factor: 'Steigungsfaktor' }

export default function TrainingSettings() {
  const { canControl } = useAccess()
  const [settings, setSettings] = useState<Settings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const active = useRef<AbortController | null>(null)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    active.current = controller
    settingsRequest(controller.signal).then(value => {
      if (!controller.signal.aborted) { setSettings(value); setError(null) }
    }).catch(failure => {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Einstellungen nicht verfügbar.')
    }).finally(() => { if (active.current === controller) active.current = null })
    return () => controller.abort()
  }, [revision])
  useEffect(() => () => active.current?.abort(), [])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canControl || !settings || active.current) return
    const data = new FormData(event.currentTarget)
    const values = Object.fromEntries(Object.keys(labels).map(key => {
      const text = String(data.get(key) ?? '').trim()
      return [key, text ? Number(text) : NaN]
    }))
    const proposed = { ...values, total_mass_kg: values.rider_mass_kg + values.bike_mass_kg, revision: settings.revision }
    if (!validSettings(proposed)) { setError('Bitte gültige Werte innerhalb der angegebenen Grenzen eingeben.'); return }
    const controller = new AbortController()
    active.current = controller
    setBusy(true); setError(null); setSaved(false)
    try {
      const response = await settingsRequest(controller.signal, proposed)
      if (!controller.signal.aborted) { setSettings(response); setSaved(true) }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Speichern fehlgeschlagen.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      if (active.current === controller) active.current = null
    }
  }
  return <section aria-labelledby="settings-title" className="training-settings">
    <h2 id="settings-title">Fahrer- und Trainingseinstellungen</h2>
    <p>Vor dem Vorbereiten speichern. Änderungen gelten für die nächste Trainingseinheit;
      bereits vorbereitete Einheiten behalten ihre Werte. Der Steigungsfaktor verändert die Mock-Last.</p>
    {!settings && !error && <p>Einstellungen werden geladen …</p>}
    {settings && <form key={settings.revision} onSubmit={event => { void save(event) }}>
      <fieldset disabled={!canControl || busy} className="settings-fields">
        <legend>Für neue Trainingseinheiten</legend>
        {Object.entries(labels).map(([key, label]) => {
          const name = key as keyof typeof labels
          const [min, max] = settingBounds[name]
          return <label key={key}>{label}
            <input name={key} type="number" required min={min} max={max} step="any"
              defaultValue={settings[name]} onChange={() => setSaved(false)} />
            <span className="hint">{min.toLocaleString('de-DE')} bis {max.toLocaleString('de-DE')}</span>
          </label>
        })}
        <button type="submit">Einstellungen speichern</button>
      </fieldset>
      <p>Gespeicherte Gesamtmasse: {settings.total_mass_kg.toLocaleString('de-DE')} kg · Revision {settings.revision}</p>
    </form>}
    {saved && <p role="status">Einstellungen gespeichert. Sie gelten ab der nächsten Vorbereitung.</p>}
    {error && <p role="alert" className="error">{error}</p>}
    <button className="secondary" disabled={busy} onClick={() => { setSaved(false); setRevision(v => v + 1) }}>Gespeicherte Werte neu laden</button>
  </section>
}
