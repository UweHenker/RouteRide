import asyncio

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_history import flush
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.domain.training_analysis import analyse_training
from routeride.main import create_app


def point(sequence, elapsed, power=100, cadence=60, heart=100, state="running"):
    return dict(
        sequence=sequence,
        elapsed_s=elapsed,
        power_w=power,
        cadence_rpm=cadence,
        heart_rate_bpm=heart,
        state=state,
    )


def rows():
    return [
        point(1, 0),
        point(2, 1),
        point(3, 4, 300, 90, 140),
        point(4, 4, 999, 200, 250, "paused"),
        point(5, 4, 999, 200, 250, "paused"),
        point(6, 4, 300, 90, 140),
        point(7, 6, 0, 0, None),
        point(8, 7, None, 80, 120),
        point(9, 7, None, None, None, "finished"),
    ]


def test_time_weighting_zero_missing_pause_and_mechanical_work_reference():
    value = analyse_training(iter(rows()), active_s=7, last_sequence=9)
    assert value.power.average == pytest.approx(1000 / 6)
    assert value.power.measured_s == 6 and value.power.coverage_pct == pytest.approx(600 / 7)
    assert value.cadence.average == pytest.approx(410 / 7)
    assert value.cadence.measured_s == 7
    assert value.heart_rate.average == 128 and value.heart_rate.measured_s == 5
    assert value.max_heart_rate_bpm == 140  # The paused 250 bpm does not count.
    assert value.work_kj == 1 and not value.recording_incomplete


def test_checkpoints_do_not_weight_means_or_integrate_any_extra_work():
    original = rows()
    duplicate = point(3, 1, 900, 200, 225)
    modified = [
        original[0],
        original[1],
        duplicate,
        *[{**row, "sequence": row["sequence"] + 1} for row in original[2:]],
    ]
    result = analyse_training(modified, active_s=7, last_sequence=10)
    reference = analyse_training(original, active_s=7, last_sequence=9)
    assert result.power == reference.power and result.work_kj == reference.work_kj
    assert result.max_heart_rate_bpm == 225  # A valid instantaneous active maximum.


def test_zero_duration_old_pulse_fields_and_terminal_unknowns_are_not_filled():
    initial = analyse_training([point(1, 0)], active_s=0, last_sequence=1)
    assert initial.power.average is None and initial.work_kj is None
    assert initial.power.coverage_pct is None and initial.max_heart_rate_bpm == 100
    old = [{k: v for k, v in row.items() if k != "heart_rate_bpm"} for row in rows()]
    result = analyse_training(old, active_s=8, last_sequence=9)
    assert result.heart_rate.average is None and result.max_heart_rate_bpm is None
    assert result.power.measured_s == 6 and result.work_kj == 1
    assert result.recording_incomplete  # Last persisted time does not reach the snapshot.
    terminal = analyse_training(
        [point(1, 0), point(2, 1), point(3, 2, None, None, None, "finished")],
        active_s=2,
        last_sequence=3,
    )
    assert terminal.power.measured_s == 1 and terminal.power.average == 100
    assert terminal.power.coverage_pct == 50 and terminal.work_kj == 0.1


def test_sequence_gaps_large_time_gaps_and_incomplete_archives():
    result = analyse_training(
        [point(1, 0), point(2, 1), point(4, 2, 200), point(5, 8, 300)], active_s=8, last_sequence=5
    )
    assert result.power.measured_s == 1 and result.work_kj == 0.1
    assert result.recording_incomplete
    assert analyse_training(
        [point(1, 0)], active_s=0, last_sequence=1, recording_incomplete=True
    ).recording_incomplete
    assert analyse_training([], active_s=2, last_sequence=3).recording_incomplete


@pytest.mark.parametrize(
    "changes",
    [
        {"power_w": -1},
        {"power_w": float("nan")},
        {"cadence_rpm": True},
        {"heart_rate_bpm": 255},
        {"heart_rate_bpm": 0},
    ],
)
def test_invalid_values_are_unknown_instead_of_zero(changes):
    value = analyse_training([point(1, 0), {**point(2, 1), **changes}], active_s=1, last_sequence=2)
    field = (
        "power" if "power_w" in changes else "cadence" if "cadence_rpm" in changes else "heart_rate"
    )
    assert getattr(value, field).average is None
    assert value.recording_incomplete


@pytest.mark.parametrize(
    "points",
    [
        [point(1, 1), point(2, 0)],
        [point(1, 0), point(1, 1)],
        [point(1, float("nan"))],
        [point(1, -1)],
    ],
)
def test_invalid_order_or_time_is_rejected(points):
    with pytest.raises(ValueError):
        analyse_training(points, active_s=2, last_sequence=2)


def test_api_pending_snapshot_full_raw_values_and_restart(session_client):
    c, clocks, app = session_client
    sid = prepare(c).json()["id"]
    assert c.get(f"/api/v1/history/{sid}/analysis").status_code == 404
    c.portal.call(pulse, clocks[-1])
    action(c, sid, "start")
    flush(c, app)
    assert c.get(f"/api/v1/history/{sid}/analysis").status_code == 409
    c.portal.call(pulse, clocks[-1], 2)
    action(c, sid, "pause")
    c.portal.call(pulse, clocks[-1], 20)
    action(c, sid, "resume")
    c.portal.call(pulse, clocks[-1], 3)
    action(c, sid, "stop")
    flush(c, app)
    csv = c.get(f"/api/v1/history/{sid}/csv").content
    fit = c.get(f"/api/v1/history/{sid}/fit").content
    before = c.get("/api/v1/sessions/current").json()
    response = c.get(f"/api/v1/history/{sid}/analysis")
    assert response.status_code == 200, response.text
    value = response.json()
    assert value["active_s"] == pytest.approx(5)
    assert value["power"]["average"] == 150 and value["power"]["measured_s"] == pytest.approx(5)
    assert value["power"]["coverage_pct"] == 100 and value["work_kj"] == pytest.approx(0.75)
    assert value["cadence"]["average"] == 80 and value["heart_rate"]["average"] is None
    assert c.get("/api/v1/sessions/current").json() == before
    assert c.get(f"/api/v1/history/{sid}/csv").content == csv
    assert c.get(f"/api/v1/history/{sid}/fit").content == fit
    assert "no-store" in response.headers["cache-control"]
    with TestClient(
        create_app(library_path=app.state.history.repository.database.path)
    ) as restarted:
        assert restarted.get(f"/api/v1/history/{sid}/analysis").json() == value


def test_analysis_uses_bounded_raw_pages_not_reduced_preview():
    from routeride.application.history import HistoryService

    class Repo:
        def __init__(self):
            self.pages = []

        def samples(self, session_id, after, through, limit=500):
            self.pages.append((after, through, limit))
            return [
                point(i, i - 1, 500 if i == 501 else 100)
                for i in range(after + 1, min(after + limit, through) + 1)
            ]

        def preview(self, *_):
            raise AssertionError("Reduced preview must not determine statistics")

    repo = Repo()
    result = asyncio.run(
        HistoryService(repo).analysis(
            dict(id="synthetic", elapsed_s=1000, last_sequence=1001, status="stopped")
        )
    )
    assert result.power.average == pytest.approx(100.4)
    assert result.work_kj == 100.4 and result.power.measured_s == 1000
    assert [p[0] for p in repo.pages] == [0, 500, 1000, 1001]


def test_analysis_lan_readers_are_authenticated_and_read_only():
    with TestClient(lan_app(), base_url=ORIGIN) as c:
        path = "/api/v1/history/11111111-1111-4111-8111-111111111111/analysis"
        assert c.get(path).status_code == 401
        headers, _ = login(c)
        assert c.get(path, headers=headers).status_code == 404  # Reader allowed, ID absent.


def test_reduced_pulse_preview_preserves_missing_and_cross_page_sequence_gaps():
    from routeride.persistence.history import SQLiteHistoryRepository

    def row(sequence, heart=120, state="running"):
        return dict(
            sequence=sequence,
            elapsed_s=sequence - 1,
            power_w=100,
            cadence_rpm=80,
            virtual_speed_mps=5,
            heart_rate_bpm=heart,
            state=state,
        )

    assert SQLiteHistoryRepository._preview_point([row(1), row(2, None)])["heart_rate_bpm"] is None
    assert (
        SQLiteHistoryRepository._preview_point([row(1), row(2, 180, "paused")])["heart_rate_bpm"]
        is None
    )
    old = row(1)
    old.pop("heart_rate_bpm")
    assert SQLiteHistoryRepository._preview_point([old])["heart_rate_bpm"] is None
    repo = object.__new__(SQLiteHistoryRepository)
    repo.samples = lambda session, after, through: (
        [row(1)] if after == 0 else [row(3)] if after == 1 else []
    )
    preview = repo.preview("synthetic", 3)
    assert preview[0]["heart_rate_bpm"] == 120 and preview[1]["heart_rate_bpm"] is None


def test_interval_limit_tolerates_floating_point_roundoff_but_not_real_gaps():
    elapsed = 5 + 1e-9
    report = analyse_training([point(1, 0), point(2, elapsed)], active_s=elapsed, last_sequence=2)
    assert report.power.average == pytest.approx(100)
    assert report.power.coverage_pct == 100 and not report.recording_incomplete
    gap = analyse_training([point(1, 0), point(2, 6)], active_s=6, last_sequence=2)
    assert gap.power.average is None and gap.recording_incomplete
