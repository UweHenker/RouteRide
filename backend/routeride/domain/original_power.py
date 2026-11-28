"""Approximate calm-air pedal power from the recorded ride, never a measured watt value."""

from bisect import bisect_left, bisect_right
from math import atan, cos, isfinite

from routeride.domain.original_ride import OriginalRide
from routeride.domain.physics import GRAVITY_MPS2, PhysicsParameters
from routeride.domain.route_profile import SegmentProfile, interpolate

WINDOW_S = 10.0
MAX_GAP_S = 30.0
MAX_RECORDED_SPEED_MPS = 30.0
MAX_ESTIMATED_POWER_W = 5000.0


def estimate_original_power(
    reference: OriginalRide,
    segment: SegmentProfile,
    elapsed_s: float,
    parameters: PhysicsParameters,
) -> float | None:
    """Time-window work balance: elevation, rolling, drag and kinetic-energy change.

    Uses session mass/Crr and default aero/efficiency, without grade_factor or measured
    weather. Gaps/implausible speeds/heights produce unknown, downhill demand floors at zero.
    """
    if reference.status != "available" or not isfinite(elapsed_s) or elapsed_s < 0:
        return None
    duration = reference.times_s[-1]
    if elapsed_s >= duration:
        return 0.0
    low, high = max(0.0, elapsed_s - WINDOW_S / 2), min(duration, elapsed_s + WINDOW_S / 2)
    if high <= low:
        return None
    validation_low, validation_high = max(0.0, low - 2), min(duration, high + 2)
    first = max(0, bisect_right(reference.times_s, validation_low) - 1)
    last = min(len(reference.times_s) - 1, bisect_left(reference.times_s, validation_high))
    for i in range(first, last):
        dt = reference.times_s[i + 1] - reference.times_s[i]
        speed = (reference.distances_m[i + 1] - reference.distances_m[i]) / dt
        if dt > MAX_GAP_S or not 0 <= speed <= MAX_RECORDED_SPEED_MPS:
            return None
    d0, d1 = reference.distance_at(low), reference.distance_at(high)
    speed = (d1 - d0) / (high - low)
    if speed < 0.01:
        return 0.0
    p0, p1 = interpolate(segment, d0), interpolate(segment, d1)
    h0, h1 = p0.smoothed_elevation_m, p1.smoothed_elevation_m
    if h0 is None or h1 is None:
        return None
    grade = (h1 - h0) / (d1 - d0)
    if not isfinite(grade) or abs(grade) > 1:
        return None

    def local_speed(t: float) -> float:
        a, b = max(0, t - 2), min(duration, t + 2)
        return (reference.distance_at(b) - reference.distance_at(a)) / (b - a)

    gravity = parameters.total_mass_kg * GRAVITY_MPS2 * (h1 - h0) / (high - low)
    rolling = parameters.crr * parameters.total_mass_kg * GRAVITY_MPS2 * cos(atan(grade)) * speed
    air = 0.5 * parameters.air_density_kg_m3 * parameters.cda_m2 * speed**3
    kinetic = (
        0.5
        * parameters.effective_mass_kg
        * (local_speed(high) ** 2 - local_speed(low) ** 2)
        / (high - low)
    )
    power = max(0.0, (gravity + rolling + air + kinetic) / parameters.efficiency)
    return power if isfinite(power) and power <= MAX_ESTIMATED_POWER_W else None
