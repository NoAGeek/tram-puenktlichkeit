"""Neue Rohdaten übernehmen und Fahrten neu berechnen.  [Mo]

Wird vom Befehl ``build-trips`` UND vom Dashboard benutzt,
darum steht es hier an einer Stelle statt zweimal.
"""

from tramcheck import storage, trips
from tramcheck.config import Config


def update_database(config: Config) -> tuple[int, int, int]:
    """Rohdaten aus ``config.raw_dir`` übernehmen, dann alle Fahrten neu berechnen.

    Returns:
        (Anzahl Rohdaten-Dateien, neu übernommene Abfragen, berechnete Fahrten)
    """
    conn = storage.connect(config.database_path)
    raw_files = sorted(config.raw_dir.glob("*.db"))
    imported = sum(storage.import_database(conn, path) for path in raw_files)

    observations = storage.load_observations(conn)
    poll_times = storage.load_successful_poll_times(conn)
    new_trips = trips.build_trips(observations, poll_times)
    storage.replace_trips(conn, new_trips)
    conn.close()
    return len(raw_files), imported, len(new_trips)
