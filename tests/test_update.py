"""Test für update_database: Rohdaten rein, Fahrten raus."""

from dataclasses import replace

from conftest import t
from tramcheck import models, storage, update
from tramcheck.config import load_config


def test_update_database_imports_raw_files_and_builds_trips(tmp_path):
    config = replace(
        load_config("config.toml"),
        database_path=tmp_path / "main.db",
        raw_dir=tmp_path / "raw",
    )
    config.raw_dir.mkdir()

    # Eine Rohdaten-Datei mit derselben Fahrt in zwei Abfragen, danach eine leere Abfrage
    raw = storage.connect(config.raw_dir / "lauf1.db")
    for minute, departures in [(0, True), (1, True), (2, False)]:
        rows = []
        if departures:
            rows = [models.Departure(
                fetched_at=t(8, minute), line="2", stop_id=322, direction="R", towards="Dornbach",
                time_planned=t(8, 5), time_real=t(8, 7), realtime_supported=True,
            )]
        storage.save_poll(raw, t(8, minute), True, rows)
    raw.close()

    raw_files, imported, trip_count = update.update_database(config)
    assert (raw_files, imported, trip_count) == (1, 3, 1)

    conn = storage.connect(config.database_path)
    [trip] = storage.load_trips(conn)
    assert trip.status == models.STATUS_OK
    assert trip.delay_seconds == 120

    # Nochmal laufen lassen: nichts Neues, gleiches Ergebnis
    assert update.update_database(config) == (1, 0, 1)
