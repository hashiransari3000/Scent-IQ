"""Train and compare ScentIQ models against held-out perfume groups."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import (
    accuracy_score, average_precision_score, classification_report, confusion_matrix,
    f1_score, recall_score, silhouette_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import normalize
from sklearn.tree import DecisionTreeClassifier, export_text
from threadpoolctl import threadpool_limits

from scentiq.prepare_data import LABELS, MODEL_FEATURE_COLUMNS

SEED = 42
CLUSTER_COUNTS = (4, 6, 8, 12)
CLUSTER_FIT_LIMIT = 16_000
SILHOUETTE_LIMIT = 1_500
MIN_FEATURE_COUNT = 10
VIBES = {
    "Clean and fresh": {"citrus", "fresh", "green", "aquatic", "ozonic"},
    "Warm and cozy": {"amber", "vanilla", "warm spicy", "sweet", "balsamic"},
}


def perfume_groups(catalogue):
    brand = catalogue["brand"].fillna("").str.strip().str.casefold()
    collection = catalogue["collection"].fillna("").str.strip().str.casefold()
    name = catalogue["name"].fillna("").str.strip().str.casefold()
    groups = brand + " | name | " + name
    return groups.mask(collection.ne(""), brand + " | collection | " + collection)


def split_catalogue(catalogue):
    labeled = catalogue.loc[catalogue["wear_time_label"].notna()]
    groups = perfume_groups(catalogue)
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    folds = [
        labeled.index[test] for _, test in cv.split(
            labeled, labeled["wear_time_label"], groups.loc[labeled.index]
        )
    ]
    validation, test = folds[:2]
    train = np.concatenate(folds[2:])
    held_groups = groups.loc[np.concatenate([validation, test])]
    scent_train = catalogue.index[~groups.isin(held_groups)]
    assert not set(groups.loc[train]) & set(held_groups)
    assert not set(groups.loc[validation]) & set(groups.loc[test])
    return train, validation, test, scent_train


def scent_records(catalogue):
    for values in catalogue[MODEL_FEATURE_COLUMNS].fillna("").itertuples(index=False, name=None):
        yield {
            f"{column}={token}": 1
            for column, field in zip(MODEL_FEATURE_COLUMNS, values)
            for token in field.split("|") if token
        }


def scent_matrix(catalogue, vectorizer, feature_indices):
    """Encode raw scent strings using the vocabulary learned from training rows."""
    return vectorizer.transform(scent_records(catalogue))[:, feature_indices].tocsr()


def add_clusters(matrix, clusters, count):
    one_hot = csr_matrix(
        (np.ones(len(clusters), dtype=np.float32), (np.arange(len(clusters)), clusters)),
        shape=(len(clusters), count),
    )
    return hstack([matrix, one_hot], format="csr")


def choose_clusters(train_scent, validation_scent):
    rng = np.random.default_rng(SEED)
    fit_rows = rng.choice(
        train_scent.shape[0], min(train_scent.shape[0], CLUSTER_FIT_LIMIT), replace=False
    )
    validation_rows = rng.choice(
        validation_scent.shape[0], min(validation_scent.shape[0], SILHOUETTE_LIMIT),
        replace=False,
    )
    fitness = train_scent[fit_rows]
    sample = validation_scent[validation_rows]
    candidates = []
    models = {}
    for k in CLUSTER_COUNTS:
        model = KMeans(n_clusters=k, n_init=5, random_state=SEED)
        model.fit(fitness)
        labels = model.predict(sample)
        score = float(silhouette_score(sample, labels))
        candidates.append({"k": k, "validation_silhouette": score, "training_inertia": float(model.inertia_)})
        models[k] = model
        print(f"K={k}: validation silhouette {score:.4f}", flush=True)
    chosen = max(candidates, key=lambda candidate: candidate["validation_silhouette"])
    return models[chosen["k"]], candidates, fit_rows


def describe_clusters(model, vectors, perfumes, feature_names):
    labels = model.predict(vectors)
    distances = model.transform(vectors)
    result = []
    for cluster, center in enumerate(model.cluster_centers_):
        member_positions = np.flatnonzero(labels == cluster)
        representatives = member_positions[np.argsort(distances[member_positions, cluster])[:3]]
        leading_features = [feature_names[i] for i in np.argsort(center)[::-1] if center[i] > 0]
        result.append({
            "cluster": cluster,
            "training_sample_size": int(len(member_positions)),
            "top_notes": [feature.removeprefix("notes=") for feature in leading_features if feature.startswith("notes=")][:5],
            "top_accords": [feature.removeprefix("accords=") for feature in leading_features if feature.startswith("accords=")][:5],
            "examples": perfumes.iloc[representatives]["name"].tolist(),
        })
    return result


def choose_tree(train, labels_train, validation, labels_validation):
    trials = []
    trial_metrics = []
    for depth in (6, 12, 24):
        for leaf in (15, 50):
            for weights in (None, "balanced"):
                model = DecisionTreeClassifier(
                    criterion="entropy", max_depth=depth, min_samples_leaf=leaf,
                    class_weight=weights, random_state=SEED,
                ).fit(train, labels_train)
                predicted = model.predict(validation)
                score = f1_score(labels_validation, predicted, average="macro")
                trials.append((score, model))
                trial_metrics.append({
                    "max_depth": depth, "min_samples_leaf": leaf, "class_weight": weights,
                    "macro_f1": float(score),
                    "night_recall": float(recall_score(
                        labels_validation, predicted, labels=["Night"], average="macro", zero_division=0
                    )),
                })
    score, winner = max(trials, key=lambda trial: trial[0])
    return winner, float(score), trial_metrics


def classification_metrics(model, features, labels):
    predictions = model.predict(features)
    return {
        "accuracy": float(accuracy_score(labels, predictions)),
        "macro_f1": float(f1_score(labels, predictions, average="macro")),
        "labels": LABELS,
        "confusion_matrix": confusion_matrix(labels, predictions, labels=LABELS).tolist(),
        "per_class": {
            label: scores for label, scores in classification_report(
                labels, predictions, labels=LABELS, output_dict=True, zero_division=0
            ).items() if label in LABELS
        },
    }


def evaluate_rankings(test, model, test_features, *, model_name="tree"):
    probabilities = model.predict_proba(test_features)
    scores = pd.DataFrame(probabilities, index=test.index, columns=model.classes_)
    ranked = []
    accord_tokens = test["accords"].fillna("").str.split("|").map(set)
    for vibe, vibe_accords in VIBES.items():
        candidate_ids = test.index[accord_tokens.map(vibe_accords.intersection).map(bool)]
        candidates = test.loc[candidate_ids]
        for wear_time in ("Day", "Night"):
            relevance = candidates["wear_time_label"].isin([wear_time, "Either"])
            scores_for_context = scores.loc[candidate_ids, wear_time] + scores.loc[candidate_ids, "Either"]
            compare = {
                model_name: scores_for_context,
                "popularity": candidates["vote_count"].fillna(0),
            }
            results = {}
            for name, score in compare.items():
                ordered = pd.DataFrame({"score": score, "id": candidates["id"]}).sort_values(
                    ["score", "id"], ascending=[False, True]
                ).index
                top_three = candidates.loc[ordered[:3]]
                results[name] = {
                    "precision_at_3": float(relevance.loc[top_three.index].mean()),
                    "exact_wear_time_at_3": int(top_three["wear_time_label"].eq(wear_time).sum()),
                    "average_precision": float(average_precision_score(relevance, score)),
                    "top_3": top_three["name"].tolist(),
                }
            ranked.append({
                "vibe": vibe, "wear_time": wear_time, "candidates": len(candidates),
                "relevant_fraction": float(relevance.mean()), **results,
            })
    return ranked


def train_models(source, output_dir):
    catalogue = pd.read_csv(source, dtype={"id": "string"})
    catalogue = catalogue.loc[catalogue["has_scent_features"]].reset_index(drop=True)
    train_idx, validation_idx, test_idx, scent_train_idx = split_catalogue(catalogue)
    scent_train = catalogue.loc[scent_train_idx]
    validation, test = catalogue.loc[validation_idx], catalogue.loc[test_idx]
    y_train = catalogue.loc[train_idx, "wear_time_label"]
    y_validation = validation["wear_time_label"]
    y_test = test["wear_time_label"]

    vectorizer = DictVectorizer(dtype=np.float32)
    vocab_train = vectorizer.fit_transform(scent_records(scent_train))
    feature_indices = np.flatnonzero(np.asarray(vocab_train.sum(axis=0)).ravel() >= MIN_FEATURE_COUNT)
    feature_names = vectorizer.get_feature_names_out()[feature_indices]
    base_all = scent_matrix(catalogue, vectorizer, feature_indices)
    # Normalize only the clustering inputs so long ingredient lists do not dominate.
    cluster_all = normalize(base_all)
    cluster_fit = cluster_all[scent_train_idx]
    kmeans, k_trials, cluster_sample = choose_clusters(cluster_fit, cluster_all[validation_idx])
    cluster_profiles = describe_clusters(
        kmeans, cluster_fit[cluster_sample], scent_train.iloc[cluster_sample], feature_names
    )
    all_clusters = kmeans.predict(cluster_all)
    augmented_all = add_clusters(base_all, all_clusters, kmeans.n_clusters)
    test_sample = np.random.default_rng(SEED).choice(test_idx, min(len(test), SILHOUETTE_LIMIT), replace=False)
    test_silhouette = float(silhouette_score(cluster_all[test_sample], all_clusters[test_sample]))

    baseline = DummyClassifier(strategy="most_frequent").fit(base_all[train_idx], y_train)
    classifiers = {"majority_baseline": (baseline, base_all, None)}
    validation_trials = {}
    for name, features in [("tree_notes", base_all), ("tree_notes_and_cluster", augmented_all)]:
        model, score, validation_trials[name] = choose_tree(
            features[train_idx], y_train, features[validation_idx], y_validation
        )
        classifiers[name] = (model, features, score)
        print(f"{name}: validation macro F1 {score:.4f}", flush=True)

    chosen_name = max(
        ("tree_notes", "tree_notes_and_cluster"), key=lambda name: classifiers[name][2]
    )
    selected, selected_features, _ = classifiers[chosen_name]
    report = {
        "split": {
            "seed": SEED, "scent_training_rows": len(scent_train),
            "tree_training_rows": len(y_train), "validation_rows": len(y_validation),
            "test_rows": len(y_test), "test_labels": y_test.value_counts().to_dict(),
        },
        "scent_features": len(feature_indices),
        "kmeans": {
            "selected_k": kmeans.n_clusters, "fit_sample_size": len(cluster_sample),
            "test_silhouette": test_silhouette, "trials": k_trials, "profiles": cluster_profiles,
        },
        "classification": {},
        "selected_tree_by_validation": chosen_name,
        "scenario_rankings": evaluate_rankings(test, selected, selected_features[test_idx]),
    }
    for name, (model, features, score) in classifiers.items():
        report["classification"][name] = classification_metrics(model, features[test_idx], y_test)
        if score is not None:
            report["classification"][name].update({
                "validation_macro_f1": score,
                "validation_trials": validation_trials[name],
                "parameters": {key: model.get_params()[key] for key in ("max_depth", "min_samples_leaf", "class_weight")},
            })

    rule_features = list(feature_names)
    if chosen_name == "tree_notes_and_cluster":
        rule_features.extend(f"cluster={i}" for i in range(kmeans.n_clusters))
    report["selected_tree_rules_preview"] = export_text(
        selected, feature_names=rule_features, max_depth=2, class_names=list(selected.classes_)
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "vectorizer": vectorizer, "feature_indices": feature_indices, "kmeans": kmeans,
        "tree": selected, "uses_cluster": chosen_name == "tree_notes_and_cluster",
    }, output_dir / "scentiq_models.joblib", compress=3)
    (output_dir / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved evaluation and fitted models in {output_dir}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/processed/perfumes_clean.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/models"))
    args = parser.parse_args()
    with threadpool_limits(limits=2):
        train_models(args.source, args.output_dir)


if __name__ == "__main__":
    main()
