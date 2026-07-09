# Decisions MLOps — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORE**

## 1. Pourquoi XGBoost

- Dataset tabulaire, petit (140 observations), fortement desequilibre
  (5 clients en churn, 3.6 %) -- un boosting d'arbres regularise generalise
  mieux qu'un reseau de neurones sur un volume aussi faible, et reste
  interpretable (feature importance native).
- Hyperparametres volontairement conservateurs pour limiter le sur-apprentissage
  vu le volume : `max_depth=2`, `n_estimators=150`, `learning_rate=0.05`,
  `subsample=0.8`, `colsample_bytree=0.7`, `reg_lambda=2.0`, `min_child_weight=2`
  (voir `ml/model.py::PARAMS_XGB`).
- Alternative ecartee : regression logistique -- moins adaptee aux interactions
  non lineaires entre variables comportementales (recence, engagement, credit).

## 2. Structure des modules (`ml/data.py`, `ml/model.py`, `ml/registry.py`)

Le code ML suit une separation stricte des responsabilites, une fonction par
etape, sans classe :

- `ml/data.py` : `load_data` (lecture DuckDB) -> `get_X_y` (selection des
  colonnes, exclusion des fuites) -> `split_data` (train/test) ->
  `preprocess_data` (encodage, `fit=True` sur le train / `fit=False` sur le
  test pour garantir des colonnes identiques).
- `ml/model.py` : `train_model` (entrainement) et `evaluate_model`
  (metriques + drift, voir section 3).
- `ml/registry.py` : `save_model` (log MLflow + comparaison + promotion) et
  `load_model` (charge le champion actuel), plus `champion_actuel()`,
  `version_production()` et `rollback()` pour l'operation manuelle.
- `pipelines/run_ml_pipeline.py::main()` enchaine les quatre etapes
  lineairement, sans logique metier propre.

### Fuite de donnees (data leakage)

`churn_flag` est **defini** comme `recence_jours > 60` (voir
`dbt_project/models/marts/customer_360.sql`). Entrainer un modele avec
`recence_jours` (ou `derniere_txn_datetime`) en feature serait tautologique :
le modele apprendrait uniquement le seuil de definition du label, pas un
comportement predictif exploitable en amont.

`ml/data.py::COLONNES_EXCLUES` retire explicitement ces colonnes (ainsi que
les identifiants et dates brutes), pour ne garder que des signaux predictifs
legitimes : profil, position financiere, activite hors recence (volumes,
montants), engagement, credit.

## 3. Split train/test et volume de donnees

`ml/data.py::split_data` fait un split unique stratifie (80/20,
`train_test_split(..., stratify=y)`), plutot qu'une validation croisee.

**Limite connue et assumee** : avec seulement 5 clients en churn sur 140, un
test a 20 % (28 lignes) ne contient qu'1 seul cas positif en moyenne -- l'AUC
mesuree sur un test aussi petit est statistiquement volatile (observe : 0.93
sur le split courant, `random_state=42`). C'est une regression methodologique
assumee par rapport a la CV 5-fold utilisee dans la version precedente du
pipeline (qui moyennait l'AUC sur 5 folds, un estimateur plus stable) --
le split train/test simple a ete retenu pour suivre le pattern de reference
du projet (separation stricte load -> split -> train -> evaluate). La
stratification (`stratify=y`) reste appliquee pour garantir qu'au moins un
cas positif atterrit dans le test, mais ne compense pas completement la
taille du jeu. Ne pas sur-interpreter un AUC individuel comme une garantie
de performance en production.

## 4. Determinisme

`n_jobs=1` est fixe explicitement dans `PARAMS_XGB`. Sans cela, le tree method
`hist` de XGBoost n'est pas reproductible bit-a-bit entre executions
multi-threadees (ordre de sommation flottante non garanti) : deux runs avec le
meme `random_state=42` produisaient des AUC differentes (0.80 puis 0.76 sur
des executions successives, observe pendant le developpement). Avec
`n_jobs=1`, le meme run reproduit exactement le meme resultat -- essentiel
pour comparer honnetement un challenger a son champion.

## 5. Politique de versioning (MLflow Model Registry)

A chaque run de `pipelines/run_ml_pipeline.py::main()` :

1. `train_model` entraine un challenger sur le train set.
2. `evaluate_model` calcule ses metriques sur le test set, et le drift PSI
   entre ce test set et le snapshot du run precedent
   (`data/ml_features_snapshot.parquet`, non versionne -- sans snapshot
   anterieur, le drift est simplement ignore).
3. `save_model` enregistre le challenger dans le Registry, le compare au
   champion actuel (stage `Production`), et **promeut** si
   `AUC_nouveau > AUC_champion` ET `AUC_nouveau >= 0.70` -- l'ancien champion
   passe en stage `Archived` (jamais supprime). Sinon le champion est
   conserve et le challenger est archive (decision loguee dans
   `logs/ml_*.log`, niveau WARNING).
4. Le pipeline applique ensuite le champion actif (nouveau ou conserve) aux
   140 clients et ecrit les scores dans `main_ml.ml_scores` (DuckDB).

## 6. Rollback

```bash
# 1. Repositionner manuellement une version anterieure en Production
mlflow models transition --model-name databank-churn-model \
    --version <N> --stage Production
```

```python
# 2. Reappliquer ce champion aux clients sans reentrainer
from ml.registry import load_model
from ml.data import load_data, get_X_y, preprocess_data
from pipelines.run_ml_pipeline import _ecrire_scores_population
from config import DUCKDB_PATH

df = load_data(str(DUCKDB_PATH), table="main_marts.customer_360")
X, _ = get_X_y(df, target_column="churn_flag")
preprocess_data(X, fit=True)  # reconstruit le layout one-hot courant
_ecrire_scores_population(load_model(), X, df)
```

`ml/registry.py::rollback(version)` effectue l'etape 1 par script plutot que
par CLI, si prefere. Il n'y a plus de flag `--skip-training` : `main()` suit
desormais exactement le pattern load -> split -> train -> evaluate -> save
sans branche conditionnelle, donc le rollback applique le champion
manuellement plutot que via une option de la pipeline d'entrainement.

## 7. Suivi

Page dashboard `06_ml_insights.py` : version champion + AUC, historique complet
des runs (`mlflow.search_runs`), feature importance top 10 (artefact MLflow
`feature_importance_top10.json`), rapport de drift PSI (artefact
`drift_report.json`), bouton "Forcer le reentrainement".
