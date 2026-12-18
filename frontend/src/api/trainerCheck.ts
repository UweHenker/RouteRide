import { apiFetch } from './request'

export interface TrainerCheckSample {
  elapsed_s: number; flags_hex: string | null; raw_hex: string
  power_w: number | null; cadence_rpm: number | null; speed_kmh: number | null; error: string | null
}
export interface TrainerCheckResult {
  name: string; duration_s: number; connection_lost: boolean; control_point_present: boolean
  features: { machine_bits_hex: string; target_bits_hex: string; machine: string[]; target: string[] }
  power_range: { minimum_w: number; maximum_w: number; increment_w: number } | null
  power_range_error: string | null
  samples: TrainerCheckSample[]; dropped_samples: number; decoded_samples: number
  flags_seen: string[]; writes_sent: number
}

const nullableNumber = (v: unknown) => v === null || typeof v === 'number'
const strings = (v: unknown) => Array.isArray(v) && v.every(s => typeof s === 'string')

function valid(v: TrainerCheckResult): boolean {
  return !!v && typeof v.name === 'string' && typeof v.duration_s === 'number'
    && typeof v.connection_lost === 'boolean' && typeof v.control_point_present === 'boolean'
    && !!v.features && typeof v.features.machine_bits_hex === 'string' && typeof v.features.target_bits_hex === 'string'
    && strings(v.features.machine) && strings(v.features.target)
    && (v.power_range === null || ['minimum_w', 'maximum_w', 'increment_w'].every(k => typeof (v.power_range as Record<string, unknown>)[k] === 'number'))
    && (v.power_range_error === null || typeof v.power_range_error === 'string')
    && Array.isArray(v.samples) && v.samples.length <= 64 && v.samples.every(s => !!s && typeof s.elapsed_s === 'number'
      && typeof s.raw_hex === 'string' && (s.flags_hex === null || typeof s.flags_hex === 'string')
      && nullableNumber(s.power_w) && nullableNumber(s.cadence_rpm) && nullableNumber(s.speed_kmh)
      && (s.error === null || typeof s.error === 'string'))
    && typeof v.dropped_samples === 'number' && typeof v.decoded_samples === 'number'
    && strings(v.flags_seen) && v.writes_sent === 0
}

/** Read-only check: connects, reads and listens about 15 s, then disconnects. */
export async function checkTrainer(id: string, signal: AbortSignal): Promise<TrainerCheckResult> {
  const response = await apiFetch('/api/v1/trainers/check', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(70000)]) })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data?.detail?.message === 'string'
    ? data.detail.message : 'Trainerprüfung fehlgeschlagen.')
  if (!valid(data)) throw new Error('Ungültiges Prüfergebnis.')
  return data
}
