"""Detect source bytes, preserving the original GPX/FIT for library and training."""

from routeride.adapters.fit_import import parse_fit
from routeride.adapters.gpx_import import parse_gpx
from routeride.domain.routes import ImportedRoute


def parse_route(payload: bytes) -> ImportedRoute:
    if payload[8:12] == b".FIT" or (payload and payload[0] in {12, 14}):
        return parse_fit(payload)
    return parse_gpx(payload)
