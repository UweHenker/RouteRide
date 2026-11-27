"""A versioned singleton in the same local SQLite database as saved routes."""

from dataclasses import asdict

from routeride.domain.library import LibraryUnavailable
from routeride.domain.settings import (
    SettingsConflict,
    SettingsSnapshot,
    SettingsUnavailable,
    TrainingSettings,
)
from routeride.persistence.database import SQLiteDatabase


class SQLiteSettingsRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def get(self) -> SettingsSnapshot:
        try:
            with self.database.connection() as connection:
                row = connection.execute("SELECT * FROM training_settings WHERE id = 1").fetchone()
                if row is None:
                    raise SettingsUnavailable("Settings record is missing")
                return SettingsSnapshot(
                    **{k: row[k] for k in SettingsSnapshot.__dataclass_fields__}
                )
        except (LibraryUnavailable, ValueError):
            raise SettingsUnavailable("Settings storage is unavailable") from None

    def save(self, settings: TrainingSettings, expected_revision: int) -> SettingsSnapshot:
        try:
            with self.database.transaction() as connection:
                changed = connection.execute(
                    """UPDATE training_settings SET rider_mass_kg=:rider_mass_kg,
                    bike_mass_kg=:bike_mass_kg, crr=:crr, grade_factor=:grade_factor,
                    revision=revision+1 WHERE id=1 AND revision=:expected_revision""",
                    {**asdict(settings), "expected_revision": expected_revision},
                )
                if changed.rowcount != 1:
                    raise SettingsConflict("Settings changed; reload before saving")
                return SettingsSnapshot(**asdict(settings), revision=expected_revision + 1)
        except LibraryUnavailable:
            raise SettingsUnavailable("Settings storage is unavailable") from None
