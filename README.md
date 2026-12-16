# ScentIQ

ScentIQ is a fragrance recommender for people who shop by situation and vibe. The planned demo asks everyday questions such as “Day or evening?” and “Clean and fresh or warm and cozy?” It uses fragrance metadata and public community votes. The project budget is $0.

## Project phases

| Phase | Work | Completion check |
| --- | --- | --- |
| 1. Data foundation | Pin the Kaggle release, clean the scent and vote columns, build wear-time labels, export a catalogue and audit report, and document the process. | Run the pipeline on the full catalogue and verify exact cutoff cases, missing data, unique IDs and class counts. |
| 2. Train and evaluate | Hold out perfumes for testing and keep related variants together where the data supports it. Fit the scent vocabulary and K-Means on the training side. Compare three classifiers: majority baseline, entropy Decision Tree, and the same tree with one-hot cluster assignments. Tune on validation data. | Report cluster silhouette and example perfumes, plus test macro F1, per-class scores, and the confusion matrix. Compare scenario rankings against a simple baseline on held-out perfumes with known labels. Save the model and a notebook explaining the results. |
| 3. Streamlit frontend | Build a recommendation quiz with plain-language choices, three ranked results, match explanations, and an ML walkthrough. Map season and projection choices to separate catalogue fields. Handle missing values and small result sets. | Try common flows such as a hot day on campus and an evening wedding. Verify mobile and desktop layouts and check that changing inputs updates the results. |
| 4. Publish and deploy | Push code to GitHub and deploy the Streamlit entry point on Community Cloud with pinned dependencies and licence attribution. Package compact serving data and model artifacts for inference. | Confirm the public deployment loads, serves recommendations, and displays the data source. Verify the app from a fresh session. |

## Reproduce Phase 1

Use Python 3.11 or newer. From the project directory, run:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scentiq.prepare_data
python -m unittest discover -s tests
```

The first run downloads and verifies the pinned Kaggle CSV. To reuse a copy you already downloaded, run `python -m scentiq.prepare_data --source /path/to/perfumes.csv`. Open `01_data_foundation.ipynb` in Jupyter for the presentation walkthrough.

| Generated file | Contents |
| --- | --- |
| `data/processed/perfumes_clean.csv` | One row per perfume, with normalized notes and accords, vote counts, wear-time label, and fields for the future app. |
| `data/processed/data_report.json` | Source checksum, label thresholds, class counts, missing votes and model candidate counts. |

## How the label works

A valid label requires both vote counts and at least **20 combined day and night votes**. At least **70% day** produces Day. At least **70% night** produces Night. Eligible rows in between receive Either. Fewer than 20 votes or missing counts leave the target blank. These thresholds are initial project settings.

The model input whitelist contains the normalized notes and accords. In Phase 2, the tree experiment can add the fitted K-Means cluster. The day and night counts and their sum are kept for label audits. Season, rating and projection fields are available for display or filters in the future app.

The full version 3 run produced **140,228 unique perfumes**, including **46,302 labeled perfumes** and **46,099 with both a label and scent fields**. Night accounted for 1,632 of all labeled rows, so model evaluation will report Night performance separately.

## Reproduce Phase 2

From the project directory, after preparing the catalogue, run:

```sh
python -m pip install -r requirements.txt
python -m scentiq.train
```

Training uses a grouped train/validation/test split with seed 42. It tests four values of K on a 16,000-row training sample and selects a tree using validation macro F1. The report contains both test comparisons and the validation trade-off between macro F1 and Night recall. Open `02_training_and_evaluation.ipynb` to walk through the results.

| Generated file | Contents |
| --- | --- |
| `data/models/evaluation.json` | Split sizes, candidate cluster scores, cluster profiles, per-class test metrics, confusion matrices, and top-three comparisons. |
| `data/models/scentiq_models.joblib` | Fitted vocabulary, retained feature indices, K-Means model, and the tree selected on validation. |

### Phase 2 results

On 9,220 held-out perfumes, test macro F1 was 0.248 for the majority baseline, 0.486 for the scent-only tree, and 0.481 for the tree with cluster assignments. The scent-only tree also led on validation and is the model saved for serving. K-Means selected four groups and produced a test silhouette of 0.034, suggesting substantial overlap.

The selected tree classified 3 of 325 Night perfumes correctly. Its evening top three included one Night and two Either perfumes in each of the two evaluated vibes. The scenario results measure agreement with community wear-time labels. They leave personal taste unevaluated.

### Course manual and model choice

The CSE 383-L manual explicitly names **Logistic Regression** in Lab Session 2, Task 5, “Compare with Other Learning Algorithms.” Lab Session 3 uses **Decision Trees**, and the later clustering exercise covers **K-Means**. The manual's index and body number the clustering exercise differently, so refer to it by its title.

For recommendations, use the weighted multinomial Logistic Regression challenger. Keep the Decision Tree as the course comparison and use K-Means to describe scent groups. The challenger reached 74.2% accuracy and 0.569 macro F1 on the reused Phase 2 holdout, with 59 of 325 Night perfumes recognized. The Decision Tree achieved 72.3% accuracy and 0.486 macro F1 and recognized 3 of 325 Night perfumes. The challenger comparison uses the existing test set and is a follow-up experiment.

After Phase 2 training, run `python -m scentiq.compare_logistic` to regenerate `data/models/logistic_challenger.joblib` and `data/models/logistic_comparison.json`.

## Run the Phase 3 app

From a fresh checkout, install the pinned dependencies with Python 3.12 and start Streamlit. The packaged catalogue and model are ready to serve.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The app begins with a fragrance quiz and offers up to three matches with plain-language explanations. The **Model results** tab displays the [model comparison report](MODEL_REPORT.md) and offers a download. The app loads the fitted model from disk for inference. Run `python -m scentiq.package_app` after rebuilding the data and models to refresh the serving files.

## Dataset

Le Decanteur, [Fragrantica Perfumes: Ratings, Notes, Votes & More, version 3](https://www.kaggle.com/datasets/ledecanteur/fragrantica-perfumes), listed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). ScentIQ normalizes scent strings and derives wear-time labels from the community vote counts. Git includes a compact serving catalogue with [attribution and licence details](deployment/README.md). The raw and full processed datasets stay local.
