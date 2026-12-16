# ScentIQ model comparison

ScentIQ predicts whether a perfume's scent profile aligns with community votes for **Day**, **Night**, or **Either**. The frontend uses weighted Logistic Regression because it scored best among the classifiers we tested and improved recognition of the rare Night class.

## Evaluation design

The catalogue contains 140,228 unique perfumes. Of these, 46,099 had both a wear-time label and scent information. We used 27,661 for supervised training, 9,218 for validation, and 9,220 for testing. We grouped by brand and collection when available, and by brand and name otherwise, to reduce overlap between splits. The scent vocabulary and clustering were fit on training-side perfumes. We used validation macro F1 to choose model settings and reused the same Phase 2 test set to compare Logistic Regression with the Decision Trees. The follow-up comparison has no second independent holdout.

The target uses at least 20 combined day and night votes. A side with at least 70% of votes sets the Day or Night label. The other eligible perfumes receive Either. The predictors use scent notes and accords, with a cluster feature in one tree experiment. The day and night vote counts are excluded from the predictors.

## Classification results

| Model | Test accuracy | Test macro F1 | Night precision | Night recall |
| --- | ---: | ---: | ---: | ---: |
| Majority-class baseline | 59.1% | 0.248 | 0.0% | 0.0% |
| Entropy Decision Tree, scent features | 72.3% | 0.486 | 15.8% | 0.9% |
| Entropy Decision Tree, scent features and K-Means cluster | 72.1% | 0.481 | 7.7% | 0.3% |
| Weighted multinomial Logistic Regression | **74.2%** | **0.569** | **21.5%** | **18.2%** |

Accuracy is the share of correct predictions. Macro F1 gives each class equal weight when averaging its F1 score. This matters because Night represents only 325 out of 9,220 test perfumes. The scent-only tree correctly identified 3 Night perfumes. Logistic Regression identified 59. Its 21.5% precision on Night means many perfumes predicted Night still had another label.

K-Means selected four clusters after comparing 4, 6, 8, and 12 clusters. The test silhouette score was **0.034**, which indicates substantial overlap. We evaluate K-Means with silhouette because its task is grouping scent profiles. The cluster feature slightly lowered the tree's test accuracy and macro F1.

## Why we switched

Logistic Regression can add evidence across many scent features. A tree routes each perfume through a sequence of individual splits. We tried several regularization strengths and three settings for class weights. Moderate weighting and stronger regularization (`C = 0.1`) scored best on validation. On the reused test set, that model gained **1.9 percentage points in accuracy** and **0.083 in macro F1** over the scent-only tree.

For a recommendation, the app filters by scent vibe and applies optional season and intensity filters. It ranks the eligible perfumes by the model score for the chosen time of day plus the score for Either. A higher score represents stronger modeled fit for the selected time.

| Held-out scenario | Decision Tree average precision | Logistic Regression average precision |
| --- | ---: | ---: |
| Clean and fresh · Daytime | 0.989 | 0.995 |
| Clean and fresh · Evening | 0.756 | 0.839 |
| Warm and cozy · Daytime | 0.976 | 0.987 |
| Warm and cozy · Evening | 0.891 | 0.930 |

The ranking evaluation treats the requested wear time and Either as relevant. All three Logistic Regression picks counted as relevant in each scenario, but its clean-and-fresh evening top three were all Either. These checks measure agreement with community wear-time labels. Individual satisfaction, the app's optional season and intensity filters, and probability calibration were outside the evaluation.

## Sources

- Data: Le Decanteur, *Fragrantica Perfumes: Ratings, Notes, Votes & More*, version 3. The listing specifies CC BY-NC-SA 4.0. [Kaggle dataset](https://www.kaggle.com/datasets/ledecanteur/fragrantica-perfumes)
- Course manual: CSE 383-L Machine Learning, Lab Session 2, Task 5 for Logistic Regression, Lab Session 3 for Decision Trees, and the clustering exercise for K-Means.
- Reproduce the tables from `data/models/evaluation.json` and `data/models/logistic_comparison.json` using the training and comparison commands in the README.
