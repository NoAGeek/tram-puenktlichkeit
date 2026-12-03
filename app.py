"""Dashboard: die Ergebnisse im Browser anschauen.  [Mo]

Starten im Terminal (im Projektordner, mit aktiver .venv):

    streamlit run app.py

Dann öffnet sich der Browser. Die Datei läuft wie ein Rezept von oben
nach unten durch: jede st.-Zeile ist ein Ding auf der Seite.
"""

import matplotlib.pyplot as plt
import streamlit as st

from tramcheck import analysis, charts, models, storage, update
from tramcheck.config import load_config

config = load_config("config.toml")
threshold_seconds = config.delay_threshold_seconds

st.set_page_config(page_title="Wie pünktlich ist die Bim?", page_icon="🚋", layout="wide")


# 1. Daten laden ------------------------------------------------------------

@st.cache_data  # nur beim ersten Öffnen rechnen, danach aus dem Speicher
def load_trips() -> list[models.Trip]:
    update.update_database(config)  # neue Rohdaten übernehmen, Fahrten berechnen
    conn = storage.connect(config.database_path)
    trips = storage.load_trips(conn)
    conn.close()
    return trips


with st.spinner("Lade Daten ..."):
    trips = load_trips()

if not trips:
    st.warning("Noch keine Daten da. Zuerst im Terminal `git pull` ausführen.")
    st.stop()

stats = analysis.compute_line_stats(trips, threshold_seconds)
first_day = min(trip.time_planned for trip in trips)
last_day = max(trip.time_planned for trip in trips)


# 2. Überschrift ------------------------------------------------------------

st.title("🚋 Wie pünktlich ist die Bim?")
st.write(
    f"Gemessen am Höchstädtplatz (2, 12, 31) und Wallensteinplatz (5), jede Minute, "
    f"vom **{first_day:%d.%m.%Y}** bis **{last_day:%d.%m.%Y}**. "
    f"Verspätet heißt: mehr als **{threshold_seconds // 60} Minuten** zu spät."
)


# 3. Eine große Zahl pro Linie ----------------------------------------------

columns = st.columns(len(stats))
for column, line in zip(columns, charts.sort_lines(stats)):
    s = stats[line]
    column.metric(
        f"Linie {line}",
        f"{s.delayed_share * 100:.1f} % verspätet",
        f"Ø {s.mean_delay_seconds / 60:+.1f} min",
        delta_color="inverse",  # mehr Verspätung = rot, nicht grün
    )


# 4. Diagramme --------------------------------------------------------------

def show(place, fig) -> None:
    """Diagramm auf der Seite anzeigen und danach schließen (spart Speicher)."""
    place.pyplot(fig)
    plt.close(fig)


st.divider()
left, right = st.columns(2)
show(left, charts.fig_delayed_share(stats, threshold_seconds))
show(right, charts.fig_delay_distribution(trips, threshold_seconds))
show(st, charts.fig_delay_by_hour(trips))


# 5. Die 10 größten Verspätungen --------------------------------------------

st.divider()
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
