"""Generate the virtual GPX for the stationary 100/150/200/150 W power test.

The route is flat (constant elevation). Its timestamps follow the nominal programme of
routeride.domain.fixed_power_test (1 s start at 0 W, 5-W ramp steps of 1 s, holds) and its
distance is what RouteRide's flat-road physics with default parameters yields at those powers.
Waypoints mark the start of each hold stage.

Usage (from the repository root):
    .venv/bin/python scripts/make_power_test_gpx.py \
        fixtures/gpx/routeride-leistungstest-100-150-200-150.gpx
"""

import sys
from datetime import UTC, datetime, timedelta
from math import cos, pi, radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routeride.domain import fixed_power_test as programme  # noqa: E402
from routeride.domain.physics import MotionState, advance  # noqa: E402

START = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
LAT_DEG = 52.0
LON0_DEG = 13.0
ELEVATION_M = 100
EARTH_RADIUS_M = 6_371_008.8
POINT_INTERVAL_S = 2


def timeline() -> tuple[list[tuple[float, float, int]], list[tuple[float, float, int, float]]]:
    """Returns (t_s, distance_m, power_w) per second and hold-start waypoints."""
    segments: list[tuple[int, float, str, int]] = [(0, programme.STEP_INTERVAL_S, "start", 0)]
    segments += [(s.target_w, s.hold_s, s.phase, s.stage) for s in programme.STEPS]
    state = MotionState()
    t_s = 0.0
    rows = [(0.0, 0.0, 0)]
    holds: list[tuple[float, float, int, float]] = []
    for power_w, length_s, phase, _stage in segments:
        if phase.startswith("hold_"):
            holds.append((t_s, state.distance_m, power_w, length_s))
        whole = int(length_s)
        for _ in range(whole):
            state = advance(state, 1.0, power_w, 0.0).state
            t_s += 1
            rows.append((t_s, state.distance_m, power_w))
    return rows, holds


def _lon(distance_m: float) -> float:
    return LON0_DEG + distance_m / (EARTH_RADIUS_M * cos(radians(LAT_DEG))) * 180 / pi


def _time(t_s: float) -> str:
    return (START + timedelta(seconds=t_s)).strftime("%Y-%m-%dT%H:%M:%SZ")


def build() -> str:
    rows, holds = timeline()
    total_s, total_m, _ = rows[-1]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="RouteRide" xmlns="http://www.topografix.com/GPX/1/1">',
        "  <metadata>",
        "    <name>RouteRide Leistungstest 100-150-200-150 W</name>",
        "    <desc>Virtuelle flache Strecke passend zum stationären Leistungsstufentest: "
        "100 W 3 min, 150 W 3 min, 200 W 1 min, 150 W 2 min, Rampen 5 W/s. "
        f"Nominal {int(total_s)} s, {total_m:.0f} m. Synthetische Koordinaten.</desc>",
        f"    <time>{_time(0)}</time>",
        "  </metadata>",
    ]
    for index, (t_s, distance_m, power_w, hold_s) in enumerate(holds, start=1):
        lines += [
            f'  <wpt lat="{LAT_DEG:.8f}" lon="{_lon(distance_m):.8f}">',
            f"    <ele>{ELEVATION_M}</ele>",
            f"    <time>{_time(t_s)}</time>",
            f"    <name>Stufe {index}: {power_w} W</name>",
            f"    <desc>{power_w} W für {int(hold_s)} s halten</desc>",
            "  </wpt>",
        ]
    lines += ["  <trk>", "    <name>RouteRide Leistungstest 100-150-200-150 W</name>",
              "    <trkseg>"]
    for t_s, distance_m, _ in rows:
        if int(t_s) % POINT_INTERVAL_S and t_s != total_s:
            continue
        lines += [
            f'      <trkpt lat="{LAT_DEG:.8f}" lon="{_lon(distance_m):.8f}">'
            f"<ele>{ELEVATION_M}</ele><time>{_time(t_s)}</time></trkpt>"
        ]
    lines += ["    </trkseg>", "  </trk>", "</gpx>", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    Path(sys.argv[1]).write_text(build(), encoding="utf-8", newline="\n")
