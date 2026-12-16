"""Create the compact serving files for Streamlit Community Cloud."""

import argparse
from pathlib import Path
from shutil import copyfile

import pandas as pd

from scentiq.prepare_data import MODEL_FEATURE_COLUMNS, SEASON_COLUMNS

SERVING_COLUMNS = [
    "id", "name", "brand", "has_scent_features", *MODEL_FEATURE_COLUMNS,
    *SEASON_COLUMNS, "sillage_avg",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("deployment"))
    args = parser.parse_args()
    catalogue = pd.read_csv(
        "data/processed/perfumes_clean.csv", usecols=SERVING_COLUMNS, dtype={"id": "string"}
    )
    serving = catalogue.loc[catalogue["has_scent_features"], SERVING_COLUMNS]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    serving.to_csv(
        args.output_dir / "catalogue.csv.gz",
        index=False,
        compression={"method": "gzip", "compresslevel": 6, "mtime": 0},
    )
    copyfile(
        "data/models/logistic_challenger.joblib", args.output_dir / "logistic_model.joblib"
    )
    print(f"Packaged {len(serving):,} scents and the fitted classifier in {args.output_dir}.")


if __name__ == "__main__":
    main()
