"""Ride summary and its PDF (#176)."""

import re

import pytest
from test_history import flush
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_analysis import point
from test_training_engine import pulse

from routeride.domain.ride_summary import duration_text, started_text, summary_rows, value_text
from routeride.domain.summary_pdf import summary_pdf
from routeride.domain.training_analysis import analyse_training


def test_ascent_sums_only_climbs_and_ignores_missing_heights():
    heights = [100.0, 102.5, 101.0, None, 104.0, 104.0, float("nan"), 103.0, 106.0]
    samples = [dict(point(i + 1, i), elevation_m=h) for i, h in enumerate(heights)]
    value = analyse_training(iter(samples), active_s=len(heights) - 1, last_sequence=len(heights))
    # 100 → 102.5 (+2.5), → 101, → 104 (+3), → 104, → 103, → 106 (+3)
    assert value.ascent_m == pytest.approx(8.5)
    without = analyse_training(iter([point(1, 0), point(2, 1)]), active_s=1, last_sequence=2)
    assert without.ascent_m is None


def test_summary_rows_use_german_notation():
    rows = dict(summary_rows(active_s=3725.4, distance_m=12345.0, average_speed_mps=25.2 / 3.6,
                             ascent_m=123.6, average_cadence_rpm=82.4, average_power_w=None))
    assert rows == {
        "Trainingszeit": "1:02:05",
        "Distanz": "12,3 km",
        "Ø Geschwindigkeit": "25,2 km/h",
        "Höhenmeter": "124 m",
        "Ø Trittfrequenz": "82 U/min",
        "Ø Leistung": "Unbekannt",
    }
    assert value_text(1234.5, "m", 1) == "1.234,5 m"
    assert duration_text(float("nan")) == "Unbekannt"
    assert started_text("kein Datum") == "Unbekannt"
    started = started_text("2026-12-19T13:05:00+00:00")
    assert re.fullmatch(r"\d\d\.\d\d\.2026, \d\d:\d\d Uhr", started)


def test_pdf_is_a_valid_single_page_with_escaped_text():
    payload = summary_pdf("Zusammenfassung", ["Strecke: Höhe (Test) \\ ÄÖÜß"],
                          [("Ø Leistung", "165 W")], ["Hinweis\x00mit Steuerzeichen"])
    assert payload.startswith(b"%PDF-1.4\n") and payload.endswith(b"%%EOF\n")
    assert b"/Count 1" in payload and b"/BaseFont /Helvetica" in payload
    assert "(Strecke: Höhe \\(Test\\) \\\\ ÄÖÜß)".encode("cp1252") in payload
    assert "(Ø Leistung)".encode("cp1252") in payload and b"\x00" not in payload
    start = int(payload.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    assert payload[start:].startswith(b"xref\n0 7\n")
    for number, offset in enumerate(re.findall(rb"(\d{10}) 00000 n", payload), start=1):
        assert payload[int(offset):].startswith(f"{number} 0 obj".encode())
    long = summary_pdf("T", ["x" * 500], [], [])
    assert b"x" * 91 not in long


def test_api_summary_and_pdf_after_the_ride(session_client):
    c, clocks, app = session_client
    sid = prepare(c).json()["id"]
    assert c.get(f"/api/v1/history/{sid}/summary.pdf").status_code == 404
    c.portal.call(pulse, clocks[-1])
    action(c, sid, "start")
    flush(c, app)
    assert c.get(f"/api/v1/history/{sid}/summary.pdf").status_code == 409
    c.portal.call(pulse, clocks[-1], 3)
    action(c, sid, "stop")
    flush(c, app)
    value = c.get(f"/api/v1/history/{sid}/analysis").json()
    assert value["distance_m"] > 0
    assert value["average_speed_mps"] == pytest.approx(value["distance_m"] / value["active_s"])
    assert value["ascent_m"] is not None and value["ascent_m"] >= 0
    pdf = c.get(f"/api/v1/history/{sid}/summary.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith(
        'attachment; filename="routeride-zusammenfassung-20')
    assert pdf.content.startswith(b"%PDF-1.4") and b"Trainingszeit" in pdf.content
    assert "simulierten Trainerquelle".encode("cp1252") in pdf.content
    assert c.get("/api/v1/history/11111111-1111-4111-8111-111111111111/summary.pdf") \
        .status_code == 404
    assert c.get("/api/v1/history/not-a-uuid/summary.pdf").status_code == 422
