import type { TrainingSession } from '../src/api/sessions'
export const readySession: TrainingSession = {
  recording_status: 'not_started',
  id: 'training-1', route_id: null, route_name: 'Testtraining', track_index: 0, segment_index: 0,
  settings: { rider_mass_kg: 75, bike_mass_kg: 10, total_mass_kg: 85, crr: 0.004, grade_factor: 1, revision: 0 },
  load: { mode: 'simulation', raw_torque_nm: null, applied_torque_nm: null, target_power_w: null,
    command_gear: null, limited_by: [], max_torque_nm: 25, max_power_w: 300, torque_rate_nm_s: 5, hardware_validated: false },
  gear: { number: 12, ratio: 1.398983, start_gear: 12, revision: 0, input_source: null,
    min_gear: 1, max_gear: 24, load_strategy: 'simulation', load_effective: false, click_status: 'not_integrated',
    shift_mode: 'manual', cadence_band: [70, 92], target_power_w: 100, auto_resume_s: null,
    ratios: Array.from({ length: 24 }, (_, i) => Math.round(0.6 * 1.08 ** i * 1e6) / 1e6) },
  state: 'ready', reason: 'ready', distance_m: 0, length_m: 100, remaining_m: 100,
  speed_mps: 0, elapsed_s: 0, power_w: 150, cadence_rpm: 80, sample_age_s: 0,
  sample_timeout_s: 5, elevation_m: 100, trainer_speed_mps: 5,
  latitude_deg: 52.52, longitude_deg: 13.4,
  original: { status: 'missing_time', distance_m: null, elevation_m: null,
    latitude_deg: null, longitude_deg: null, duration_s: null, finished: false },
  grade_pct: 0, applied_grade_pct: null, stop_confirmed: null, telemetry_ready: true,
  trainer_type: 'mock', stored: false, events: [],
}
export const runningSession: TrainingSession = {
  ...readySession, state: 'running', reason: 'running', distance_m: 10, remaining_m: 90,
  speed_mps: 4, elapsed_s: 3, applied_grade_pct: 0,
}
export const pausedSession: TrainingSession = {
  ...runningSession, state: 'paused', reason: 'paused', speed_mps: 0,
  applied_grade_pct: null, stop_confirmed: true,
}
export const recordedSession: TrainingSession = {
  ...runningSession, latitude_deg: 52.5201, longitude_deg: 13.4001,
  original: { status: 'available', distance_m: 40, elevation_m: 104,
    latitude_deg: 52.5204, longitude_deg: 13.4004, duration_s: 10, finished: false },
}
