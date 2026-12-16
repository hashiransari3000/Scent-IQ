"""Evaluate a logistic-regression challenger on the Phase 2 split."""

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from scentiq.train import SEED, classification_metrics, evaluate_rankings, scent_matrix, split_catalogue


def compare(source, model_dir):
    catalogue = pd.read_csv(source, dtype={"id": "string"})
    catalogue = catalogue.loc[catalogue["has_scent_features"]].reset_index(drop=True)
    train, validation, test, _ = split_catalogue(catalogue)
    bundle = joblib.load(model_dir / "scentiq_models.joblib")
    phase_two = json.loads((model_dir / "evaluation.json").read_text(encoding="utf-8"))
    target = catalogue["wear_time_label"]
    if not (
        len(train) == phase_two["split"]["tree_training_rows"]
        and len(validation) == phase_two["split"]["validation_rows"]
        and len(test) == phase_two["split"]["test_rows"]
        and target.loc[test].value_counts().to_dict() == phase_two["split"]["test_labels"]
    ):
        raise ValueError("Regenerate the Phase 2 models on this catalogue before comparing.")

    encoded = scent_matrix(catalogue, bundle["vectorizer"], bundle["feature_indices"])
    counts = target.loc[train].value_counts()
    moderate_weights = {
        label: float((len(train) / (len(counts) * count)) ** 0.5)
        for label, count in counts.items()
    }
    trials = []
    best_model, best_score = None, -1.0
    for weight_name, weights in [
        ("none", None), ("moderate", moderate_weights), ("balanced", "balanced")
    ]:
        for regularization in (0.1, 1.0, 10.0):
            model = LogisticRegression(
                C=regularization, class_weight=weights, max_iter=500, random_state=SEED,
            ).fit(encoded[train], target.loc[train])
            predictions = model.predict(encoded[validation])
            score = float(f1_score(target.loc[validation], predictions, average="macro"))
            settings = {"class_weights": weight_name, "C": regularization, "validation_macro_f1": score}
            trials.append(settings)
            if score > best_score:
                best_model, best_score, best_settings = model, score, settings

    results = {
        "selected_settings": best_settings,
        "validation_trials": trials,
        "test": classification_metrics(best_model, encoded[test], target.loc[test]),
        "scenario_rankings": evaluate_rankings(
            catalogue.loc[test], best_model, encoded[test], model_name="logistic"
        ),
    }
    joblib.dump(
        {"vectorizer": bundle["vectorizer"], "feature_indices": bundle["feature_indices"], "model": best_model},
        model_dir / "logistic_challenger.joblib", compress=3,
    )
    (model_dir / "logistic_comparison.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/processed/perfumes_clean.csv"))
    parser.add_argument("--model-dir", type=Path, default=Path("data/models"))
    args = parser.parse_args()
    with threadpool_limits(limits=2):
        results = compare(args.source, args.model_dir)
    print(json.dumps({key: results[key] for key in ("selected_settings", "test")}, indent=2))


if __name__ == "__main__":
    main()
