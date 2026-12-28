"""The frontend validator must accept every load state the backend can send.

RR-RIDE-2 raised the ftms_gear torque rate and added ``grade_limit`` without
updating ``frontend/src/api/sessions.ts``; the UI then rejected every session
as "Ungültiger Trainingszustand". This test reads the validator source so such
drift fails here instead of on the trainer.
"""

import re
from pathlib import Path

from routeride.domain.load_strategy import FTMS_GEAR_LOAD_LIMITS, MOCK_LOAD_LIMITS

ROOT = Path(__file__).resolve().parents[2]
SESSIONS_TS = ROOT / "frontend" / "src" / "api" / "sessions.ts"
BACKEND = ROOT / "backend" / "routeride"
FLAG_SOURCES = (
    BACKEND / "domain" / "load_strategy.py",
    BACKEND / "domain" / "ride_load.py",
    BACKEND / "application" / "training.py",
)
FLAG_PATTERNS = (
    re.compile(r'flags\.append\("([a-z_]+)"\)'),
    re.compile(r'limited_by=\(\*[\w.]+, "([a-z_]+)"\)'),
    re.compile(r'\(\*target\.limited_by, "([a-z_]+)"\)'),
    re.compile(r'LoadTarget\([^)]*\("([a-z_]+)",\)\)'),
)


def _validator() -> str:
    source = SESSIONS_TS.read_text(encoding="utf-8")
    start = source.index("function validLoad(")
    return source[start : source.index("\n}", start)]


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def test_ftms_gear_limits_match_frontend_validator() -> None:
    validator = _validator()
    limits = FTMS_GEAR_LOAD_LIMITS
    expected = (
        f"? v.max_torque_nm === {_number(limits.max_torque_nm)}"
        f" && v.max_power_w === {_number(limits.max_power_w)}"
        f" && v.torque_rate_nm_s === {_number(limits.torque_rate_nm_s)}"
    )
    assert expected in validator


def test_mock_limits_match_frontend_validator() -> None:
    validator = _validator()
    limits = MOCK_LOAD_LIMITS
    expected = (
        f": v.max_torque_nm === {_number(limits.max_torque_nm)}"
        f" && v.max_power_w === {_number(limits.max_power_w)}"
        f" && v.torque_rate_nm_s === {_number(limits.torque_rate_nm_s)}"
    )
    assert expected in validator


def test_every_backend_limit_flag_is_accepted_by_frontend() -> None:
    match = re.search(r"v\.limited_by\.every\(flag => \[([^\]]*)\]", _validator())
    assert match is not None
    accepted = set(re.findall(r"'([a-z_]+)'", match.group(1)))
    emitted: set[str] = set()
    for path in FLAG_SOURCES:
        text = path.read_text(encoding="utf-8")
        for pattern in FLAG_PATTERNS:
            emitted.update(pattern.findall(text))
    assert {"grade_limit", "coasting", "rate_limit", "starting"} <= emitted
    assert emitted <= accepted, sorted(emitted - accepted)


def test_keep_awake_values_match_frontend() -> None:
    from typing import get_args

    from routeride.application.keep_awake import KeepAwakeStatus

    source = SESSIONS_TS.read_text(encoding="utf-8")
    match = re.search(r"export const keepAwakeStates = \[([^\]]*)\]", source)
    assert match is not None
    assert set(re.findall(r"'([a-z_]+)'", match.group(1))) == set(get_args(KeepAwakeStatus))


def test_zwift_click_is_gone_from_the_session_contract() -> None:
    """#257, ADR 0057: neither side knows a Click state or a Click as gear input any more."""
    from routeride.api.sessions import GearResponse

    assert "click_status" not in GearResponse.model_fields
    source = SESSIONS_TS.read_text(encoding="utf-8")
    assert "click" not in source.lower()


def test_shift_mode_contract_matches_frontend() -> None:
    from routeride.domain.auto_shift import MANUAL_HOLD_S, SHIFT_BAND_RPM

    source = SESSIONS_TS.read_text(encoding="utf-8")
    assert "v.input_source === 'auto'" in source
    assert "v.shift_mode === 'manual' || v.shift_mode === 'auto'" in source
    assert "(v.cadence_band[0] as number) < 50 ||" in source
    assert 50 <= SHIFT_BAND_RPM[0] < SHIFT_BAND_RPM[1] <= 150
    assert "finite(v.target_power_w) && v.target_power_w > 0" in source
    assert f"v.auto_resume_s <= {int(MANUAL_HOLD_S)} && v.shift_mode === 'manual'" in source
