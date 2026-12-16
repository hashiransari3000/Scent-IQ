# Serving files and attribution

`catalogue.csv.gz` adapts Le Decanteur’s **Fragrantica Perfumes: Ratings, Notes, Votes & More**, version 3. The catalogue contains only the columns used to serve recommendations. Scent lists were normalized, and entries without scent descriptions were excluded. It is redistributed under the dataset's [Creative Commons Attribution-NonCommercial-ShareAlike 4.0 licence](https://creativecommons.org/licenses/by-nc-sa/4.0/). [Source dataset](https://www.kaggle.com/datasets/ledecanteur/fragrantica-perfumes)

`logistic_model.joblib` is the fitted weighted multinomial Logistic Regression classifier and scent vocabulary from ScentIQ's training pipeline. Streamlit loads the packaged files directly. Run `python -m scentiq.package_app` after training to recreate them.
