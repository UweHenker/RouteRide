"""Time-weighted statistics from recorded active-time intervals, independent of I/O."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Any

MAX_INTERVAL_S = 5.0
TIME_EPSILON_S = 1e-6


@dataclass(frozen=True)
class MetricAnalysis:
    average: float | None
    measured_s: float
    coverage_pct: float | None


@dataclass(frozen=True)
class TrainingAnalysis:
    active_s: float
    power: MetricAnalysis
    cadence: MetricAnalysis
    heart_rate: MetricAnalysis
    max_heart_rate_bpm: int | None
    work_kj: float | None
    recording_incomplete: bool
    # #176: climbed metres of the ridden route from the recorded elevations; None without heights.
    ascent_m: float | None = None


def known(value: Any, *, heart_rate: bool = False) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and isfinite(value)
        and (1 <= value <= 254 and int(value) == value if heart_rate else value >= 0)
    )


def analyse_training(
    samples: Iterable[Mapping[str, Any]],
    *,
    active_s: float,
    last_sequence: int,
    recording_incomplete: bool = False,
) -> TrainingAnalysis:
    if not known(active_s) or type(last_sequence) is not int or not 1 <= last_sequence <= 100000:
        raise ValueError("Invalid analysis snapshot")
    fields = ("power_w", "cadence_rpm", "heart_rate_bpm")
    integrals = dict.fromkeys(fields, 0.0)
    measured = dict.fromkeys(fields, 0.0)
    maximum: int | None = None
    ascent = 0.0
    last_elevation: float | None = None
    previous: Mapping[str, Any] | None = None
    previous_elapsed = 0.0
    previous_sequence = count = 0
    incomplete = recording_incomplete
    for point in samples:
        sequence, elapsed = point.get("sequence"), point.get("elapsed_s")
        if (
            type(sequence) is not int
            or not previous_sequence < sequence <= last_sequence
            or not known(elapsed)
            or not previous_elapsed <= elapsed <= active_s + TIME_EPSILON_S
        ):
            raise ValueError("Invalid recorded sequence or elapsed time")
        consecutive = sequence == previous_sequence + 1
        incomplete |= not consecutive
        count += 1
        heart = point.get("heart_rate_bpm")
        elevation = point.get("elevation_m")
        if isinstance(elevation, (int, float)) and not isinstance(elevation, bool) \
                and isfinite(elevation):
            # The position only moves while riding, so a pause adds no climb.
            if last_elevation is not None and elevation > last_elevation:
                ascent += elevation - last_elevation
            last_elevation = float(elevation)
        duration = elapsed - previous_elapsed
        eligible = (
            previous is not None
            and consecutive
            and previous.get("state") == "running"
            and 0 < duration <= MAX_INTERVAL_S + TIME_EPSILON_S
        )
        incomplete |= duration > MAX_INTERVAL_S + TIME_EPSILON_S
        if (point.get("state") == "running" or eligible) and known(heart, heart_rate=True):
            maximum = max(maximum or 0, int(heart))
        if eligible:
            for field in fields:
                value = point.get(field)
                if known(value, heart_rate=field == "heart_rate_bpm"):
                    measured[field] += duration
                    integrals[field] += duration * value
                elif value is not None:
                    incomplete = True
        previous, previous_elapsed, previous_sequence = point, elapsed, sequence
    incomplete |= count != last_sequence or previous_sequence != last_sequence
    if abs(previous_elapsed - active_s) > TIME_EPSILON_S:
        incomplete = True

    def metric(field: str) -> MetricAnalysis:
        seconds, integral = measured[field], integrals[field]
        if not isfinite(integral) or seconds > active_s + TIME_EPSILON_S:
            raise ValueError("Analysis exceeds recorded active time")
        return MetricAnalysis(
            integral / seconds if seconds > 0 else None,
            seconds,
            min(100.0, seconds / active_s * 100) if active_s > 0 else None,
        )

    return TrainingAnalysis(
        active_s,
        metric("power_w"),
        metric("cadence_rpm"),
        metric("heart_rate_bpm"),
        maximum,
        integrals["power_w"] / 1000 if measured["power_w"] > 0 else None,
        incomplete,
        ascent if last_elevation is not None else None,
    )
