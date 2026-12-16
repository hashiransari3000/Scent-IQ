from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

from scentiq.recommend import (
    PROJECTION_CHOICES, SEASON_CHOICES, TIME_CHOICES, recommend, score_catalogue,
)
from scentiq.train import VIBES

ROOT = Path(__file__).resolve().parent
CATALOGUE = ROOT / "deployment/catalogue.csv.gz"
CHALLENGER = ROOT / "deployment/logistic_model.joblib"
if not CATALOGUE.is_file() or not CHALLENGER.is_file():
    CATALOGUE = ROOT / "data/processed/perfumes_clean.csv"
    CHALLENGER = ROOT / "data/models/logistic_challenger.joblib"
REPORT = ROOT / "MODEL_REPORT.md"


@st.cache_resource(show_spinner="Scoring the fragrance catalogue…")
def get_catalogue(catalogue_path, model_path, catalogue_modified, model_modified):
    return score_catalogue(catalogue_path, model_path)


def hero():
    image = ROOT / "assets/fragrance-hero.jpg"
    photo = ""
    if image.exists():
        image_data = b64encode(image.read_bytes()).decode("ascii")
        photo = (
            f'<img src="data:image/jpeg;base64,{image_data}" '
            'alt="Green glass perfume bottle on pale limestone beside a lime wedge">'
        )
    st.html(
        '<section class="hero"><div class="hero-copy">'
        '<h1>Find your<br>next scent.</h1>'
        '<p>Pick the moment and the mood. ScentIQ will find up to three fragrances that fit.</p>'
        f'</div><div class="hero-photo">{photo}</div></section>'
    )


def show_picks(picks, time, vibe, season, projection):
    if picks.empty:
        st.info("No fragrances matched these filters. Try Any season or Any intensity.")
        return
    st.html('<h2 class="heading">Your matches</h2>')
    st.caption(f"{time} · {vibe} · {season} · {projection}")
    if len(picks) < 3:
        st.info(f"{len(picks)} {'match' if len(picks) == 1 else 'matches'} for these filters.")

    cards = []
    for pick in picks.itertuples():
        accords = escape(", ".join(pick.matching_accords))
        notes = escape(", ".join(pick.notes.split("|")[:8])) if isinstance(pick.notes, str) else "Unavailable"
        brand = escape(pick.brand) if isinstance(pick.brand, str) else ""
        name = escape(pick.name) if isinstance(pick.name, str) else "Unnamed fragrance"
        details = [
            f"The model's {escape(time.lower())} fit score was {pick.match_score:.4f} out of 1. "
            "It includes fragrances predicted to suit either time of day."
        ]
        if season != "Any season":
            details.append(f"{escape(season)} accounts for at least a quarter of its recorded season votes.")
        if projection != "Any intensity":
            details.append(f"Community projection votes match your {escape(projection.lower())} preference.")
        cards.append(
            f'<article class="result-card"><div class="card-top"><span class="card-brand">{brand}</span>'
            '</div>'
            f'<h3>{name}</h3><p>Scent profile includes {accords}.</p>'
            f'<details><summary>Why this match?</summary><p>{" ".join(details)}</p>'
            f'<p><strong>Listed notes</strong> {notes}</p></details></article>'
        )
    st.html('<div class="result-grid">' + "".join(cards) + "</div>")


def discovery():
    hero()
    st.html('<h2 class="heading">What are you in the mood for?</h2>')
    with st.form("discovery"):
        when, mood, weather, strength = st.columns(4)
        time = when.selectbox("When are you wearing it?", list(TIME_CHOICES))
        vibe = mood.selectbox("What vibe fits?", list(VIBES))
        season = weather.selectbox("Season", list(SEASON_CHOICES))
        projection = strength.selectbox("How noticeable?", PROJECTION_CHOICES)
        submitted = st.form_submit_button("Find my scents", type="primary")
    if submitted:
        st.session_state["last_search"] = (time, vibe, season, projection)
    if "last_search" not in st.session_state:
        return
    if not CATALOGUE.is_file() or not CHALLENGER.is_file():
        st.error("The catalogue or trained model is missing. Follow the setup steps in the project README.")
        return
    catalogue = get_catalogue(CATALOGUE, CHALLENGER, CATALOGUE.stat().st_mtime_ns, CHALLENGER.stat().st_mtime_ns)
    search = st.session_state["last_search"]
    show_picks(recommend(catalogue, *search), *search)


st.set_page_config(page_title="ScentIQ · Find your next scent", page_icon="🌿", layout="wide")
st.html(ROOT / "assets/style.css")
st.html('<div class="brand"><span class="brand-mark" aria-hidden="true">✳</span>ScentIQ</div>')
discovery_tab, report_tab = st.tabs(["Find a scent", "Model results"])
with discovery_tab:
    discovery()
with report_tab:
    st.markdown(REPORT.read_text(encoding="utf-8"))
    st.download_button("Download model report", REPORT.read_bytes(), file_name=REPORT.name, mime="text/markdown")
st.caption("Fragrance data from Le Decanteur’s Fragrantica dataset · CC BY-NC-SA 4.0")
