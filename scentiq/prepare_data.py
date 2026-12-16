"""Build the cleaned ScentIQ catalogue and a report from the Kaggle CSV."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.request import urlopen

import pandas as pd

SOURCE_URL = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "ledecanteur/fragrantica-perfumes/perfumes.csv?datasetVersionNumber=3"
)
SOURCE_SHA256 = "0c562835b562e516d0529bfbdbcbf003a5d1f2eaacaeaf7acbb79510c6a3ad44"
MIN_TOTAL_VOTES = 20
MAJORITY_PERCENT = 70
MODEL_FEATURE_COLUMNS = ["notes", "accords"]
NOTE_COLUMNS = ["notes_top", "notes_middle", "notes_base", "notes_flat"]
WEAR_VOTE_COLUMNS = ["day", "night"]
SEASON_COLUMNS = ["spring", "summer", "autumn", "winter"]
IDENTITY_COLUMNS = ["id", "name", "brand", "collection"]
DISPLAY_COLUMNS = ["rating_avg", "vote_count", "sillage_avg"]
SOURCE_COLUMNS = [
    *IDENTITY_COLUMNS, *NOTE_COLUMNS, "accords", *WEAR_VOTE_COLUMNS,
    *SEASON_COLUMNS, *DISPLAY_COLUMNS,
]
OUTPUT_COLUMNS = [
    *IDENTITY_COLUMNS, *MODEL_FEATURE_COLUMNS, "has_scent_features",
    *WEAR_VOTE_COLUMNS, "total_wear_votes", "wear_time_label",
    *SEASON_COLUMNS, *DISPLAY_COLUMNS,
]
LABELS = ["Day", "Night", "Either"]
WEIGHT_SUFFIX = re.compile(r":\s*\d+(?:\.\d+)?\s*$")


def source_checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def download_source(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            with urlopen(SOURCE_URL, timeout=60) as response:
                while chunk := response.read(1024 * 1024):
                    temporary.write(chunk)
            temporary.close()
            if source_checksum(temporary_path) != SOURCE_SHA256:
                raise ValueError("Downloaded CSV does not match the pinned Kaggle version.")
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def clean_scent_list(value):
    if pd.isna(value):
        return ""
    tokens = {
        " ".join(WEIGHT_SUFFIX.sub("", entry).casefold().split())
        for entry in value.split("|")
    }
    tokens.discard("")
    return "|".join(sorted(tokens))


def clean_vote_counts(series):
    counts = pd.to_numeric(series, errors="coerce")
    valid = (counts.ge(0) & counts.mod(1).eq(0)).fillna(False)
    return counts.where(valid).astype("Int64")


def label_wear_time(day, night):
    total = day + night
    eligible = total.ge(MIN_TOTAL_VOTES).fillna(False)
    labels = pd.Series(pd.NA, index=day.index, dtype="string")
    labels.loc[eligible] = "Either"
    for side, label in [(day, "Day"), (night, "Night")]:
        majority = side * 100 >= total * MAJORITY_PERCENT
        labels.loc[eligible & majority.fillna(False)] = label
    return total, labels


def prepare_catalogue(source_path):
    raw = pd.read_csv(
        source_path, usecols=SOURCE_COLUMNS, dtype="string", keep_default_na=False
    )
    raw["id"] = raw["id"].str.strip()
    catalogue = raw.drop_duplicates().copy()
    if catalogue["id"].eq("").any() or catalogue["id"].duplicated().any():
        raise ValueError("CSV has blank IDs or conflicting rows for a perfume ID.")

    for column in [*WEAR_VOTE_COLUMNS, *SEASON_COLUMNS, "vote_count"]:
        catalogue[column] = clean_vote_counts(catalogue[column])
    for column in ["rating_avg", "sillage_avg"]:
        catalogue[column] = pd.to_numeric(catalogue[column], errors="coerce")

    # Merge note tiers for the first model and keep broader accords in their own field.
    joined_notes = catalogue[NOTE_COLUMNS].agg("|".join, axis=1)
    catalogue["notes"] = joined_notes.map(clean_scent_list)
    catalogue["accords"] = catalogue["accords"].map(clean_scent_list)
    catalogue["has_scent_features"] = catalogue[MODEL_FEATURE_COLUMNS].ne("").any(axis=1)
    catalogue["total_wear_votes"], catalogue["wear_time_label"] = label_wear_time(
        catalogue["day"], catalogue["night"]
    )

    ready = catalogue["has_scent_features"] & catalogue["wear_time_label"].notna()
    report = {
        "raw_rows": len(raw),
        "unique_perfumes": len(catalogue),
        "duplicate_rows_removed": len(raw) - len(catalogue),
        "missing_or_invalid_votes": {
            column: int(catalogue[column].isna().sum()) for column in WEAR_VOTE_COLUMNS
        },
        "label_rules": {
            "minimum_total_votes": MIN_TOTAL_VOTES,
            "majority_percent": MAJORITY_PERCENT,
        },
        "labels": label_counts(catalogue["wear_time_label"]),
        "kmeans_candidates": int(catalogue["has_scent_features"].sum()),
        "decision_tree_candidates": int(ready.sum()),
        "decision_tree_labels": label_counts(catalogue.loc[ready, "wear_time_label"]),
    }
    return catalogue[OUTPUT_COLUMNS], report


def label_counts(labels):
    counts = labels.fillna("Unlabeled").value_counts()
    return {label: int(counts.get(label, 0)) for label in [*LABELS, "Unlabeled"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Use an existing copy of the version 3 CSV.")
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    source = args.source or Path("data/raw/perfumes.csv")
    if args.source is None and not source.exists():
        download_source(source)
    if source_checksum(source) != SOURCE_SHA256:
        parser.error("The source file does not match the pinned version 3 CSV.")

    catalogue, report = prepare_catalogue(source)
    report["source_sha256"] = SOURCE_SHA256
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_text = json.dumps(report, indent=2) + "\n"
    with TemporaryDirectory(dir=args.output_dir) as temporary_dir:
        staging = Path(temporary_dir)
        cleaned_csv = staging / "perfumes_clean.csv"
        data_report = staging / "data_report.json"
        catalogue.to_csv(cleaned_csv, index=False)
        data_report.write_text(report_text, encoding="utf-8")
        cleaned_csv.replace(args.output_dir / cleaned_csv.name)
        data_report.replace(args.output_dir / data_report.name)
    print(report_text, end="")


if __name__ == "__main__":
    main()
