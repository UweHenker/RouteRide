"""Run deterministic, synthetic physics examples without hardware or a server."""

from routeride.domain.physics import MotionState, advance


def main() -> None:
    print("RouteRide Fahrphysik – synthetische Rechenbeispiele, jeweils 10 s, ohne Hardware")
    scenarios: tuple[tuple[str, float | None, float, float], ...] = (
        ("Ebene, 200 W", 200, 0, 5),
        ("Anstieg 5 %, 200 W", 200, 5, 5),
        ("Gefälle -5 %, 200 W", 200, -5, 5),
        ("Ausrollen, 0 W", 0, 0, 5),
        ("Stillstand, 0 W", 0, 0, 0),
        ("Leistung unbekannt", None, -5, 5),
    )
    for name, power_w, grade_pct, initial_speed_mps in scenarios:
        result = advance(MotionState(initial_speed_mps), 10, power_w, grade_pct)
        print(
            f"{name}: {result.state.speed_mps * 3.6:.2f} km/h, "
            f"{result.state.distance_m:.2f} m, integriert={result.integrated_s:g} s, "
            f"blockiert={result.blocked_reason or 'nein'}"
        )


if __name__ == "__main__":
    main()
