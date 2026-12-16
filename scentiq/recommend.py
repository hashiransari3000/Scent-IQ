"""Rank catalogue fragrances by the selected wear-time and vibe."""

from pathlib import Path

import joblib
import pandas as pd

from scentiq.prepare_data import SEASON_COLUMNS
from scentiq.train import VIBES, scent_matrix

TIME_CHOICES = {"Daytime": "Day", "Evening": "Night"}
SEASON_CHOICES = {"Any season": None, **{name.title(): name for name in SEASON_COLUMNS}}
PROJECTION_CHOICES = ("Any intensity", "Close to the skin", "More noticeable")


def score_catalogue(catalogue_path: Path, model_path: Path) -> pd.DataFrame:
    catalogue = pd.read_csv(catalogue_path, dtype={"id": "string"})
    catalogue = catalogue.loc[catalogue["has_scent_features"]].copy()
    bundle = joblib.load(model_path)
    features = scent_matrix(catalogue, bundle["vectorizer"], bundle["feature_indices"])
    # A fragrance with no recognized model features has no scent evidence to score.
    known_scent = features.getnnz(axis=1) > 0
    catalogue = catalogue.loc[known_scent].copy()
    model = bundle["model"]
    scores = pd.DataFrame(
        model.predict_proba(features[known_scent]), index=catalogue.index, columns=model.classes_
    )
    catalogue["day_score"] = scores["Day"] + scores["Either"]
    catalogue["night_score"] = scores["Night"] + scores["Either"]
    catalogue["accord_tokens"] = catalogue["accords"].fillna("").str.split("|").map(frozenset)
    return catalogue


def recommend(catalogue, time, vibe, season, projection, limit=3):
    sentiment = VIBES[vibe]
    matched = catalogue["accord_tokens"].map(lambda accords: not accords.isdisjoint(sentiment))
    selected_season = SEASON_CHOICES[season]
    if selected_season:
        votes = catalogue[SEASON_COLUMNS].sum(axis=1)
        matched &= votes.ge(4) & catalogue[selected_season].mul(4).ge(votes)
    if projection == "Close to the skin":
        matched &= catalogue["sillage_avg"].between(1.0, 2.0)
    elif projection == "More noticeable":
        matched &= catalogue["sillage_avg"].ge(2.75)

    score_column = f"{TIME_CHOICES[time].lower()}_score"
    picks = catalogue.loc[matched].sort_values([score_column, "id"], ascending=[False, True])
    picks = picks.head(limit).copy()
    picks["match_score"] = picks[score_column]
    picks["matching_accords"] = picks["accord_tokens"].map(lambda accords: sorted(accords & sentiment))
    return picks
