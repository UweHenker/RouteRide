import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from routeride.adapters import gpx_import
from routeride.adapters.gpx_import import GPXImportError, parse_gpx
from routeride.api import routes
from routeride.main import create_app

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-track.gpx"


def document(body: str) -> bytes:
    return (
        '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test">'
        + body
        + "</gpx>"
    ).encode()


def track(point: str = '<trkpt lat="50" lon="10"><ele>100</ele></trkpt>') -> bytes:
    return document("<trk><trkseg>" + point * 2 + "</trkseg></trk>")


def test_valid_fixture_preserves_segments_coordinates_height_and_utc() -> None:
    imported = parse_gpx(FIXTURE.read_bytes())
    assert imported.name == "Synthetische Teststrecke"
    assert len(imported.tracks) == 1
    assert imported.segment_count == 2
    assert imported.point_count == 4
    first, second = imported.tracks[0].segments
    assert first.points[0].latitude_deg == 50
    assert first.points[0].longitude_deg == 10
    assert first.points[0].elevation_m == 100
    assert first.points[0].recorded_at == datetime(2026, 1, 1, 10, tzinfo=UTC)
    assert second.points[0].elevation_m is None
    assert imported.warnings[0].code == "missing_elevation"
    assert imported.warnings[0].count == 1


def test_multiple_tracks_and_empty_segments_are_preserved_with_warnings() -> None:
    payload = document(
        '<trk><name>A</name><trkseg><trkpt lat="0" lon="0"/>'
        '<trkpt lat="1" lon="1"/></trkseg><trkseg/></trk>'
        '<trk><name>B</name><trkseg><trkpt lat="2" lon="2"/></trkseg></trk>'
        "<trk><name>Leer</name></trk>"
    )
    imported = parse_gpx(payload)
    assert [item.name for item in imported.tracks] == ["A", "B", "Leer"]
    assert [len(item.segments) for item in imported.tracks] == [2, 1, 0]
    assert imported.point_count == 3
    assert {item.code: item.count for item in imported.warnings} == {
        "missing_elevation": 3,
        "short_segments": 2,
        "empty_tracks": 1,
    }


def test_prefixed_namespace_and_offset_time_are_supported() -> None:
    body = (
        track(
            '<trkpt lat="-90" lon="-180"><ele>-400</ele>'
            "<time>2026-01-01T11:00:00+01:00</time></trkpt>"
        )
        .decode()
        .replace("xmlns=", "xmlns:g=")
        .replace("<gpx ", "<g:gpx ")
        .replace("</gpx>", "</g:gpx>")
    )
    for tag in ("trk", "trkseg", "trkpt", "ele", "time"):
        body = body.replace("<" + tag, "<g:" + tag).replace("</" + tag, "</g:" + tag)
    imported = parse_gpx(body.encode())
    assert imported.tracks[0].segments[0].points[0].recorded_at.hour == 10
    assert imported.tracks[0].segments[0].points[0].elevation_m == -400


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"", "invalid_xml"),
        (b"<broken", "invalid_xml"),
        (document("<trk><trkseg>"), "invalid_xml"),
        (b'<gpx version="1.1" creator="x"/>', "unsupported_gpx"),
        (document("").replace(b'1.1"', b'1.0"', 1), "unsupported_gpx"),
        (document("").replace(b' creator="test"', b""), "unsupported_gpx"),
        (document("<rte><rtept lat='0' lon='0'/></rte>"), "no_tracks"),
        (document("<trk/>"), "empty_track"),
        (document("<trk><trkseg/></trk>"), "empty_track"),
        (document('<trk><trkseg><trkpt lat="0" lon="0"/></trkseg></trk>'), "empty_track"),
        (
            document(
                '<trk><trkseg><trkpt lat="0" lon="0"/></trkseg>'
                '<trkseg><trkpt lat="1" lon="1"/></trkseg></trk>'
            ),
            "empty_track",
        ),
    ],
)
def test_invalid_documents_have_stable_errors(payload: bytes, code: str) -> None:
    with pytest.raises(GPXImportError) as error:
        parse_gpx(payload)
    assert error.value.code == code


@pytest.mark.parametrize(
    "point",
    [
        '<trkpt lon="0"/>',
        '<trkpt lat="0"/>',
        '<trkpt lat="NaN" lon="0"/>',
        '<trkpt lat="0" lon="Inf"/>',
        '<trkpt lat="91" lon="0"/>',
        '<trkpt lat="-91" lon="0"/>',
        '<trkpt lat="0" lon="180"/>',
        '<trkpt lat="0" lon="-181"/>',
        '<trkpt lat="oops" lon="0"/>',
        '<trkpt lat="0" lon="0"><ele>NaN</ele></trkpt>',
        '<trkpt lat="0" lon="0"><ele/></trkpt>',
        '<trkpt lat="0" lon="0"><ele>10001</ele></trkpt>',
        '<trkpt lat="0" lon="0"><ele>-12001</ele></trkpt>',
        '<trkpt lat="0" lon="0"><ele>1</ele><ele>2</ele></trkpt>',
    ],
)
def test_invalid_or_implausible_points_are_not_silently_repaired(point: str) -> None:
    with pytest.raises(GPXImportError) as error:
        parse_gpx(track(point))
    assert error.value.code == "invalid_point"


@pytest.mark.parametrize(
    "timestamp", ["", "garbage", "2026-01-01T12:00:00", "2026-02-30T12:00:00Z"]
)
def test_invalid_present_timestamps(timestamp: str) -> None:
    with pytest.raises(GPXImportError) as error:
        parse_gpx(track(f'<trkpt lat="0" lon="0"><time>{timestamp}</time></trkpt>'))
    assert error.value.code == "invalid_time"


def test_missing_time_is_unknown_and_zero_height_is_known() -> None:
    imported = parse_gpx(track('<trkpt lat="90" lon="179.999"><ele>0</ele></trkpt>'))
    point = imported.tracks[0].segments[0].points[0]
    assert point.recorded_at is None
    assert point.elevation_m == 0
    assert imported.warnings == ()


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
@pytest.mark.parametrize(
    "declaration",
    [
        "<!DOCTYPE gpx>",
        '<!DOCTYPE gpx [<!ENTITY x "expanded">]>',
        '<!DOCTYPE gpx [<!ENTITY x SYSTEM "file:///definitely-not-read">]>',
        '<!DOCTYPE gpx SYSTEM "https://example.invalid/never-fetched">',
    ],
)
def test_dtd_entities_and_external_references_are_forbidden(
    encoding: str, declaration: str
) -> None:
    payload = (declaration + track().decode()).encode(encoding)
    with pytest.raises(GPXImportError) as error:
        parse_gpx(payload)
    assert error.value.code == "unsafe_xml"


def test_byte_limit_exact_boundary_and_over_limit() -> None:
    payload = track()
    assert parse_gpx(payload, max_bytes=len(payload)).point_count == 2
    with pytest.raises(GPXImportError) as error:
        parse_gpx(payload, max_bytes=len(payload) - 1)
    assert error.value.code == "file_too_large"


@pytest.mark.parametrize(
    "setting,value", [("MAX_DEPTH", 2), ("MAX_POINTS", 1), ("MAX_ELEMENTS", 3)]
)
def test_xml_resource_budgets(monkeypatch, setting: str, value: int) -> None:
    monkeypatch.setattr(gpx_import, setting, value)
    with pytest.raises(GPXImportError) as error:
        parse_gpx(track())
    assert error.value.code == "resource_limit"


def test_extension_trackpoints_are_not_imported_as_real_track_points() -> None:
    payload = track().replace(
        b"</trkpt>", b'<extensions><trkpt lat="NaN" lon="NaN"/></extensions></trkpt>'
    )
    assert parse_gpx(payload).point_count == 2


def test_api_valid_upload_returns_summary_and_warning_without_storing_route() -> None:
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/routes",
            content=FIXTURE.read_bytes(),
            headers={"content-type": "application/gpx+xml"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Synthetische Teststrecke"
    assert body["track_count"] == 1
    assert body["segment_count"] == 2
    assert body["point_count"] == 4
    assert body["stored"] is False
    assert body["warnings"][0]["code"] == "missing_elevation"


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"<broken", "invalid_xml"),
        (document("<trk/>"), "empty_track"),
        (b"<!DOCTYPE gpx>" + track(), "unsafe_xml"),
    ],
)
def test_api_error_does_not_echo_source_content(payload: bytes, code: str) -> None:
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/routes", content=payload, headers={"content-type": "application/gpx+xml"}
        )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code
    assert "<" not in response.json()["detail"]["message"]


def test_declared_oversize_is_rejected_before_parsing() -> None:
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/routes",
            content=b"x",
            headers={
                "content-type": "application/gpx+xml",
                "content-length": str(gpx_import.MAX_GPX_BYTES + 1),
            },
        )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "file_too_large"


@pytest.mark.parametrize("declared", [None, "1"])
def test_stream_limit_is_enforced_without_trusting_content_length(monkeypatch, declared) -> None:
    monkeypatch.setattr(routes, "MAX_GPX_BYTES", 64)
    received = []

    async def scenario() -> None:
        chunks = iter([b"x" * 40, b"x" * 25, b"never read"])

        async def receive() -> dict:
            chunk = next(chunks)
            received.append(chunk)
            return {"type": "http.request", "body": chunk, "more_body": True}

        headers = [(b"content-type", b"application/gpx+xml")]
        if declared is not None:
            headers.append((b"content-length", declared.encode()))
        request = Request(
            {"type": "http", "method": "POST", "path": "/api/v1/routes", "headers": headers},
            receive,
        )
        with pytest.raises(HTTPException) as error:
            await routes.import_route(request)
        assert error.value.status_code == 413

    asyncio.run(scenario())
    assert len(received) == 2


@pytest.mark.parametrize(
    "headers,status",
    [
        ({"content-type": "text/plain"}, 415),
        ({"content-type": "application/gpx+xml", "content-encoding": "gzip"}, 415),
        ({"content-type": "application/gpx+xml", "content-length": "-1"}, 400),
        ({"content-type": "application/gpx+xml", "content-length": "oops"}, 400),
    ],
)
def test_api_rejects_unsupported_transfer_metadata(headers: dict, status: int) -> None:
    with TestClient(create_app()) as client:
        response = client.post("/api/v1/routes", content=track(), headers=headers)
    assert response.status_code == status


@pytest.mark.parametrize("encoding", ["not-a-codec", "UTF-7", "UTF-32"])
def test_unsupported_xml_encoding_returns_client_error(encoding: str) -> None:
    declaration = f'<?xml version="1.0" encoding="{encoding}"?>'.encode()
    payload = declaration + track()
    with pytest.raises(GPXImportError) as error:
        parse_gpx(payload)
    assert error.value.code == "invalid_xml"
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/routes",
            content=payload,
            headers={"content-type": "application/gpx+xml"},
        )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_xml"
