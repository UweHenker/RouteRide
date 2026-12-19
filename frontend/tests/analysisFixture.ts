import type { TrainingAnalysis } from '../src/api/analysis'
export const analysisId = '11111111-1111-4111-8111-111111111111'
export function analysisFor(session_id = analysisId, active_s = 10): TrainingAnalysis {
  return { version: 1, session_id, last_sequence: 12, trainer_type: 'ble_test', status: 'stopped',
    active_s, power: { average: 150, measured_s: active_s, coverage_pct: 100 },
    cadence: { average: 80, measured_s: active_s, coverage_pct: 100 },
    heart_rate: { average: 120, measured_s: active_s / 2, coverage_pct: 50 },
    max_heart_rate_bpm: 145, work_kj: 150 * active_s / 1000, recording_incomplete: false,
    distance_m: 70 * active_s, average_speed_mps: active_s ? 70 : null, ascent_m: 12.4 }
}
