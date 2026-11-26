import { useEffect, useId, useRef, useState } from 'react'
import { previewPhysics, type PhysicsResult } from '../api/physics'

const fields = [
  { key: 'power_w', label: 'Leistung (W)', min: 0, max: 5000, step: 1 },
  { key: 'grade_pct', label: 'Streckensteigung (%)', min: -100, max: 100, step: 0.1 },
  { key: 'initial_speed_kmh', label: 'Ausgangsgeschwindigkeit (km/h)', min: 0, max: 360, step: 0.1 },
  { key: 'total_mass_kg', label: 'Gesamtmasse Fahrer und Fahrrad (kg)', min: 20, max: 500, step: 0.1 },
  { key: 'wind_mps', label: 'Wind (m/s, positiv = Gegenwind)', min: -50, max: 50, step: 0.1 },
  { key: 'duration_s', label: 'Berechnungszeit (s)', min: 0.1, max: 10, step: 0.1 },
] as const

type Values = Record<typeof fields[number]['key'], string>
const initial: Values = { power_w: '200', grade_pct: '0', initial_speed_kmh: '0',
  total_mass_kg: '85', wind_mps: '0', duration_s: '10' }
const format = (value: number) => value.toLocaleString('de-DE', {
  minimumFractionDigits: 1, maximumFractionDigits: 1,
})

export default function PhysicsPreview() {
  const id = useId()
  const [values, setValues] = useState(initial)
  const [missingPower, setMissingPower] = useState(false)
  const [result, setResult] = useState<PhysicsResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => { active.current?.abort() }, [])

  async function calculate() {
    if (active.current) return
    setResult(null)
    setError(null)
    if (fields.some(field => !(field.key === 'power_w' && missingPower)
      && (values[field.key].trim() === '' || !Number.isFinite(Number(values[field.key]))
        || Number(values[field.key]) < field.min || Number(values[field.key]) > field.max))) {
      setError('Bitte alle Werte innerhalb der angegebenen Grenzen eingeben.')
      return
    }
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    try {
      const calculated = await previewPhysics({
        power_w: missingPower ? null : Number(values.power_w), grade_pct: Number(values.grade_pct),
        initial_speed_mps: Number(values.initial_speed_kmh) / 3.6,
        total_mass_kg: Number(values.total_mass_kg), wind_mps: Number(values.wind_mps),
        duration_s: Number(values.duration_s),
      }, controller.signal)
      if (!controller.signal.aborted) setResult(calculated)
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error
        ? failure.message : 'Berechnung fehlgeschlagen.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      if (active.current === controller) active.current = null
    }
  }

  return <section aria-labelledby={`${id}-title`} className="physics-preview">
    <p className="eyebrow">Virtuelle Bewegung</p>
    <h2 id={`${id}-title`}>Fahrphysik ausprobieren</h2>
    <p>Vergleiche, wie Leistung, Steigung und Wind Deine virtuelle Fahrt verändern.
      Jedes Rechenbeispiel beginnt mit der gewählten Ausgangsgeschwindigkeit.</p>
    <form onSubmit={event => { event.preventDefault(); void calculate() }}>
      <div className="physics-inputs">
        {fields.map(field => <div key={field.key}>
          <label htmlFor={`${id}-${field.key}`}>{field.label}</label>
          <input id={`${id}-${field.key}`} type="number" required min={field.min} max={field.max}
            step={field.step} value={values[field.key]}
            disabled={busy || (field.key === 'power_w' && missingPower)}
            onChange={event => {
              setValues(previous => ({ ...previous, [field.key]: event.target.value }))
              setResult(null); setError(null)
            }} />
        </div>)}
      </div>
      <label className="physics-checkbox"><input type="checkbox" checked={missingPower} disabled={busy}
        onChange={event => {
          setMissingPower(event.target.checked); setResult(null); setError(null)
        }} /> Leistungswert fehlt</label>
      <button type="submit" disabled={busy}>{busy ? 'Wird berechnet …' : 'Fahrt berechnen'}</button>
    </form>
    {error && <p role="alert" className="error">{error}</p>}
    {result && <div className="physics-result" role="status">
      <p>{result.blocked_reason === 'missing_power' ? 'Berechnung angehalten: Leistungswert fehlt.'
        : result.blocked_reason === 'missing_grade' ? 'Berechnung angehalten: Steigung unbekannt.'
          : `${format(result.integrated_s)} Sekunden berechnet.`}</p>
      <dl>
        <div><dt>Geschwindigkeit</dt><dd>{format(result.speed_mps * 3.6)} km/h</dd></div>
        <div><dt>Zurückgelegte Distanz</dt><dd>{format(result.distance_m)} m</dd></div>
      </dl>
    </div>}
    <p className="hint">0 Watt bedeutet Ausrollen. Fehlt der Leistungswert, wird die Bewegung
      nicht fortgeschrieben. Das Rechenbeispiel steuert keinen Trainer; GPX-Trainingsfahrten folgen später.</p>
  </section>
}
