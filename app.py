"""Dashboard: die Ergebnisse im Browser anschauen.  [Mo]

Starten im Terminal (im Projektordner, mit aktiver .venv):

    streamlit run app.py

Dann öffnet sich der Browser. Die Datei läuft wie ein Rezept von oben
nach unten durch: jede st.-Zeile ist ein Ding auf der Seite. Ändert man
oben links eine Auswahl, läuft die ganze Datei einfach nochmal durch.
"""

import matplotlib.pyplot as plt
import streamlit as st

from tramcheck import analysis, charts, models, storage, update
from tramcheck.config import load_config

config = load_config("config.toml")

st.set_page_config(page_title="Wie pünktlich ist die Bim?", page_icon="🚋", layout="wide")


def show(place, fig) -> None:
    """Diagramm auf der Seite anzeigen und danach schließen (sonst füllt sich der Speicher)."""
    place.pyplot(fig)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 1. Daten laden
# ---------------------------------------------------------------------------

@st.cache_data  # nur beim ersten Mal aus der Datenbank lesen, danach aus dem Speicher
def load_all_trips() -> list[models.Trip]:
    if not config.database_path.exists():
        update.update_database(config)  # z. B. beim ersten Start: Rohdaten übernehmen
    conn = storage.connect(config.database_path)
    trips = storage.load_trips(conn)
    conn.close()
    return trips


all_trips = load_all_trips()

if not all_trips:
    st.warning("Noch keine Fahrten da. Zuerst `git pull` und dann links auf „Neue Daten übernehmen“ klicken.")
    st.stop()


# ---------------------------------------------------------------------------
# 2. Auswahl in der Seitenleiste
# ---------------------------------------------------------------------------

st.sidebar.header("Auswahl")

line_options = charts.sort_lines({trip.line for trip in all_trips})
chosen_lines = st.sidebar.multiselect("Linien", line_options, default=line_options)

first_day = min(trip.time_planned.date() for trip in all_trips)
last_day = max(trip.time_planned.date() for trip in all_trips)
chosen_days = st.sidebar.date_input("Zeitraum", (first_day, last_day), min_value=first_day, max_value=last_day)

threshold_minutes = st.sidebar.slider(
    "Verspätet heißt: mehr als ... Minuten zu spät", min_value=2, max_value=10,
    value=config.delay_threshold_seconds // 60,
)
threshold_seconds = threshold_minutes * 60

st.sidebar.divider()
if st.sidebar.button("Neue Daten übernehmen"):
    with st.spinner("Übernehme Rohdaten und berechne Fahrten neu ..."):
        raw_files, imported, trip_count = update.update_database(config)
    load_all_trips.clear()  # Speicher leeren, damit die neuen Fahrten geladen werden
    st.sidebar.success(f"{imported} neue Abfragen übernommen, {trip_count} Fahrten.")
    st.rerun()


# ---------------------------------------------------------------------------
# 3. Fahrten nach der Auswahl filtern
# ---------------------------------------------------------------------------

# Beim Zeitraum kann man erst ein Datum anklicken: dann gilt nur dieser eine Tag.
if len(chosen_days) == 2:
    start_day, end_day = chosen_days
else:
    start_day = end_day = chosen_days[0]

trips = [
    trip for trip in all_trips
    if trip.line in chosen_lines and start_day <= trip.time_planned.date() <= end_day
]

if not trips:
    st.info("Für diese Auswahl gibt es keine Fahrten.")
    st.stop()

stats = analysis.compute_line_stats(trips, threshold_seconds)


# ---------------------------------------------------------------------------
# 4. Die Seite
# ---------------------------------------------------------------------------

st.title("🚋 Wie pünktlich ist die Bim?")
st.write(
    f"Gemessen am Höchstädtplatz (2, 12, 31) und Wallensteinplatz (5), jede Minute, "
    f"vom **{start_day:%d.%m.%Y}** bis **{end_day:%d.%m.%Y}**. "
    f"Verspätet heißt: mehr als **{threshold_minutes} Minuten** zu spät."
)

# Eine große Zahl pro Linie
columns = st.columns(len(stats))
for column, line in zip(columns, charts.sort_lines(stats)):
    s = stats[line]
    if s.delayed_share is None:
        column.metric(f"Linie {line}", "–")
        continue
    column.metric(
        f"Linie {line}",
        f"{s.delayed_share * 100:.1f} % verspätet",
        f"Ø {s.mean_delay_seconds / 60:+.1f} min",
        delta_color="inverse",  # mehr Verspätung = rot, nicht grün
        help=f"{s.trips_delayed} von {s.trips_evaluated} Fahrten",
    )

st.divider()

left, right = st.columns(2)
show(left, charts.fig_delayed_share(stats, threshold_seconds))
show(right, charts.fig_delay_distribution(trips, threshold_seconds))
show(st, charts.fig_delay_by_hour(trips))

st.divider()

# Die 10 schlimmsten Verspätungen als Tabelle
st.subheader("Die 10 größten Verspätungen")
ok_trips = [trip for trip in trips if trip.status == models.STATUS_OK]
worst = sorted(ok_trips, key=lambda trip: trip.delay_seconds, reverse=True)[:10]
st.dataframe(
    [
        {
            "Linie": trip.line,
            "Datum": f"{trip.time_planned:%d.%m.%Y}",
            "Fahrplan": f"{trip.time_planned:%H:%M}",
            "Tatsächlich": f"{trip.final_time_real:%H:%M}",
            "Verspätung (min)": round(trip.delay_seconds / 60, 1),
        }
        for trip in worst
    ],
    hide_index=True,
)

# Erklärung zum Aufklappen
with st.expander("Wie wurde gemessen?"):
    unsure = sum(s.trips_unsure for s in stats.values())
    no_realtime = sum(s.trips_without_realtime for s in stats.values())
    st.markdown(
        f"""
- Jede Minute fragt ein Programm den Echtzeit-Monitor der Wiener Linien ab.
- Dieselbe Fahrt taucht dabei viele Male auf. Ihre **Verspätung** ist die
  letzte Prognose, bevor sie aus der Anzeige verschwindet, minus Fahrplan-Zeit.
- Gezählt werden nur Fahrten, bei denen wir uns sicher sind (**{len(ok_trips)}** Fahrten).
- Nicht gezählt: **{unsure}** Fahrten fielen in eine Messlücke (z. B. nachts),
  **{no_realtime}** hatten keine Echtzeitdaten.
- Zu frühe Fahrten gelten als pünktlich.
"""
    )
