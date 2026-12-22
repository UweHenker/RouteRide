"""Place names for the place-name signs (#194, ADR 0049/0050).

The backend asks the public OpenStreetMap Overpass service for the places along a route. It
identifies itself with a User-Agent, falls back to further public Overpass servers when one is busy
or unreachable, and keeps every answer on disk, so a route that was loaded once shows its signs
again without internet. Only coarse grid boxes travel, never the GPX file; the log names the server
and the outcome, never coordinates.
"""

import asyncio
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from routeride.build_info import program_version
from routeride.diagnostic_trace import DiagnosticTrace

if TYPE_CHECKING:
    from routeride.application.offline_osm import OfflineOsm

# Public Overpass servers in the EU only (#210: maps.mail.ru removed by user decision).
DEFAULT_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
# Comma-separated endpoint list; an empty value disables all network lookups (tests).
ENDPOINTS_ENV = "ROUTERIDE_OVERPASS_URLS"
REQUEST_TIMEOUT_S = 45
QUERY_TIMEOUT_S = 40
MAX_RESPONSE_BYTES = 20_000_000
MAX_BOXES = 400
MAX_BOX_AREA_DEG2 = 4.0
MAX_CACHE_FILES = 300
PLACE_KINDS = ("city", "town", "village", "hamlet")
# Road signposts (ADR 0055): destinations are tagged on the first way after a junction.
SIGNPOST_KEYS = ("destination", "destination:forward", "destination:backward")
LookupKind = Literal["places", "signposts"]

BOX = re.compile(r"-?\d{1,3}\.\d,-?\d{1,3}\.\d,-?\d{1,3}\.\d,-?\d{1,3}\.\d")
CENTRE = re.compile(r"-?\d{1,2}\.\d{2},-?\d{1,3}\.\d{2}")


class InvalidPlaceArea(ValueError):
    """The requested boxes are not the coarse grid the frontend builds."""


class PlaceServiceUnavailable(RuntimeError):
    """No Overpass server answered usefully; the message names each server's outcome."""


@dataclass(frozen=True)
class PlaceArea:
    boxes: tuple[tuple[float, float, float, float], ...]
    centre: tuple[float, float]

    @classmethod
    def parse(cls, boxes: str, centre: str) -> "PlaceArea":
        parts = boxes.split(";") if boxes else []
        if not parts or len(parts) > MAX_BOXES:
            raise InvalidPlaceArea("Anzahl der Kartenbereiche ungültig.")
        parsed: list[tuple[float, float, float, float]] = []
        for part in parts:
            if not BOX.fullmatch(part):
                raise InvalidPlaceArea("Kartenbereich ungültig.")
            south, west, north, east = (float(value) for value in part.split(","))
            if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
                raise InvalidPlaceArea("Kartenbereich ungültig.")
            # The frontend sends thin corridors along the route; a long east-west route merges
            # into one wide box, so the limit is the area, not the width.
            if (north - south) * (east - west) > MAX_BOX_AREA_DEG2:
                raise InvalidPlaceArea("Kartenbereich zu groß.")
            parsed.append((south, west, north, east))
        if not CENTRE.fullmatch(centre):
            raise InvalidPlaceArea("Mittelpunkt ungültig.")
        latitude, longitude = (float(value) for value in centre.split(","))
        if abs(latitude) > 90 or abs(longitude) > 180:
            raise InvalidPlaceArea("Mittelpunkt ungültig.")
        return cls(tuple(parsed), (latitude, longitude))

    def query(self) -> str:
        kinds = "|".join(PLACE_KINDS)
        lines = [f"[out:json][timeout:{QUERY_TIMEOUT_S}];", "("]
        for south, west, north, east in self.boxes:
            box = f"{south:.1f},{west:.1f},{north:.1f},{east:.1f}"
            lines.append(f'node["place"~"^({kinds})$"]["name"]({box});')
            lines.append(f'way["place"~"^({kinds})$"]["name"]({box});')
        latitude, longitude = self.centre
        lines += [");", "out geom;", f"is_in({latitude:.2f},{longitude:.2f})->.a;",
                  'area.a["ISO3166-1"]["admin_level"="2"];', "out tags;"]
        return "\n".join(lines)

    def signpost_query(self) -> str:
        """Roads with destination tags inside the boxes, with geometry (ADR 0055)."""
        lines = [f"[out:json][timeout:{QUERY_TIMEOUT_S}];", "("]
        for south, west, north, east in self.boxes:
            box = f"{south:.1f},{west:.1f},{north:.1f},{east:.1f}"
            lines += [f'way["highway"]["{key}"]({box});' for key in SIGNPOST_KEYS]
        lines += [");", "out tags geom;"]
        return "\n".join(lines)

    def query_for(self, kind: LookupKind) -> str:
        return self.query() if kind == "places" else self.signpost_query()


Fetch = Callable[[str, str], bytes]


def user_agent() -> str:
    return f"RouteRide/{program_version()} (+https://github.com/UweHenker/RouteRide)"


def http_fetch(endpoint: str, query: str) -> bytes:
    request = urllib.request.Request(
        endpoint,
        data=urllib.parse.urlencode({"data": query}).encode("utf-8"),
        headers={"User-Agent": user_agent(), "Accept": "application/json",
                 "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:  # noqa: S310
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("Antwort zu groß")
    return body


def configured_endpoints() -> tuple[str, ...]:
    configured = os.environ.get(ENDPOINTS_ENV)
    if configured is None:
        return DEFAULT_ENDPOINTS
    return tuple(url.strip() for url in configured.split(",") if url.strip())


def usable_answer(body: bytes) -> bytes:
    """A JSON answer with an element list and without an Overpass runtime error."""
    data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list):
        raise ValueError("keine Ortsliste")
    remark = data.get("remark")
    if isinstance(remark, str) and "error" in remark.lower():
        raise ValueError("Laufzeitfehler des Servers")
    return json.dumps({"elements": data["elements"]}, separators=(",", ":")).encode("utf-8")


def outcome(error: Exception) -> str:
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, TimeoutError) or "timed out" in str(error).lower():
        return "Zeitüberschreitung"
    if isinstance(error, urllib.error.URLError):
        return "nicht erreichbar"
    if isinstance(error, ValueError):
        return f"ungültige Antwort ({error})" if str(error) else "ungültige Antwort"
    return type(error).__name__


class PlaceLookup:
    def __init__(self, cache_dir: Path, *, trace: DiagnosticTrace | None = None,
                 fetch: Fetch = http_fetch, endpoints: Sequence[str] | None = None,
                 offline: "OfflineOsm | None" = None) -> None:
        self.cache_dir = cache_dir
        # #225, ADR 0056: installed data for Germany and France answer covered routes locally.
        self.offline = offline
        self.trace = trace
        self.fetch = fetch
        self._endpoints = tuple(endpoints) if endpoints is not None else None
        # One lock per query (#210): the same route is asked only once at a time, other routes
        # and cache hits do not wait for a slow server.
        self._locks: dict[str, tuple[asyncio.Lock, int]] = {}

    def _cache_file(self, query: str) -> Path:
        return self.cache_dir / (hashlib.sha256(query.encode("utf-8")).hexdigest() + ".json")

    def _read_cache(self, path: Path) -> bytes | None:
        try:
            body = usable_answer(path.read_bytes())
        except (OSError, ValueError):
            return None
        try:
            # A hit renews the modification time, so clean-up drops the least recently used.
            os.utime(path)
        except OSError as error:
            self._record("place_cache_touch_failed", error=type(error).__name__)
        return body

    def _acquire(self, key: str) -> asyncio.Lock:
        lock, users = self._locks.get(key, (asyncio.Lock(), 0))
        self._locks[key] = (lock, users + 1)
        return lock

    def _release(self, key: str) -> None:
        lock, users = self._locks[key]
        if users <= 1:
            del self._locks[key]
        else:
            self._locks[key] = (lock, users - 1)

    async def _cached(self, area: PlaceArea, path: Path, kind: LookupKind) -> bytes | None:
        cached = await asyncio.to_thread(self._read_cache, path)
        if cached is not None:
            self._record("place_lookup", kind=kind, outcome="Zwischenspeicher",
                         boxes=len(area.boxes))
        return cached

    def _write_cache(self, path: Path, body: bytes) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(body)
            temporary.replace(path)
            files = sorted(self.cache_dir.glob("*.json"), key=lambda p: p.stat().st_mtime)
            for old in files[:-MAX_CACHE_FILES]:
                old.unlink(missing_ok=True)
        except OSError as error:
            self._record("place_cache_failed", error=type(error).__name__)

    def _record(self, event: str, **details: str | int | bool) -> None:
        if self.trace is not None:
            self.trace.record(event, **details)

    async def lookup(self, area: PlaceArea, kind: LookupKind = "places") -> bytes:
        """Places (#194) or road signposts (ADR 0055); each query has its own cache file.

        A route covered by the installed offline data is answered from it without any request
        (ADR 0056); a read error there is logged and the online servers are asked instead.
        """
        if self.offline is not None and self.offline.covers(area):
            started = time.monotonic()
            try:
                body = await asyncio.to_thread(self.offline.answer, area, kind)
            except Exception as error:  # noqa: BLE001 - logged, then the servers are asked
                self._record("place_lookup", kind=kind, outcome="offline_failed",
                             error=type(error).__name__)
            else:
                self._record("place_lookup", kind=kind, outcome="offline", boxes=len(area.boxes),
                             elapsed_ms=round((time.monotonic() - started) * 1000))
                return body
        query = area.query_for(kind)
        path = self._cache_file(query)
        cached = await self._cached(area, path, kind)
        if cached is not None:
            return cached
        try:
            async with self._acquire(path.name):
                # A parallel request for the same route may have filled the cache meanwhile.
                cached = await self._cached(area, path, kind)
                if cached is not None:
                    return cached
                return await self._ask_servers(area, query, path, kind)
        finally:
            self._release(path.name)

    async def _ask_servers(self, area: PlaceArea, query: str, path: Path,
                           kind: LookupKind) -> bytes:
        failures: list[str] = []
        endpoints = self._endpoints if self._endpoints is not None else configured_endpoints()
        for endpoint in endpoints:
            host = urllib.parse.urlsplit(endpoint).hostname or endpoint
            started = time.monotonic()
            try:
                body = usable_answer(await asyncio.to_thread(self.fetch, endpoint, query))
            except Exception as error:  # noqa: BLE001 - every failure is reported below
                failures.append(f"{host}: {outcome(error)}")
                self._record("place_lookup", kind=kind, server=host, outcome=outcome(error),
                             elapsed_ms=round((time.monotonic() - started) * 1000))
                continue
            self._record("place_lookup", kind=kind, server=host, outcome="ok",
                         boxes=len(area.boxes),
                         elapsed_ms=round((time.monotonic() - started) * 1000))
            await asyncio.to_thread(self._write_cache, path, body)
            return body
        reason = "; ".join(failures) if failures else "kein Ortsdienst eingerichtet"
        raise PlaceServiceUnavailable(reason)
