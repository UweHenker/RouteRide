"""Program version of an installed build; the MSI build writes BUILD_VERSION."""

from pathlib import Path

DEVELOPMENT_VERSION = "Entwicklungsstand"


def program_version() -> str:
    try:
        version = Path(__file__).with_name("BUILD_VERSION").read_text(encoding="ascii").strip()
    except OSError:
        return DEVELOPMENT_VERSION
    return version or DEVELOPMENT_VERSION
