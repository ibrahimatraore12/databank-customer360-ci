# dataBank CI — Customer 360 Intelligence Platform

![CI/CD](https://github.com/ibrahimatraore12/databank-customer360-ci/actions/workflows/ci_cd.yml/badge.svg)

**Analytics Engineer : Ibrahima TRAORE**

Plateforme d'intelligence client de bout en bout pour dataBank CI : ingestion
d'un classeur Excel, modelisation dbt (Bronze -> Silver -> Gold), scoring de
churn en MLOps (XGBoost + MLflow), et dashboard Streamlit bilingue FR/EN.

---

## Demarrage rapide (3 commandes)

Prerequis : le fichier source `starter_dataset.xlsx` place dans `data/raw/`.

```bash
cp .env.example .env               # 1. configuration (valeurs par defaut suffisent en local)
docker compose up --build          # 2. build + pipeline (Bronze->Silver->Gold->ML) + dashboard
# 3. ouvrir http://localhost:8501
```

Le service `pipeline` s'execute une fois avant le `dashboard` (voir
`docker-compose.yml`) ; le dashboard ne demarre que si le pipeline retourne
`SUCCESS` (0) ou `PARTIAL` (2).

### Sans Docker (environnement pyenv)

```bash
pyenv virtualenv 3.11.9 databank-c360-env && pyenv local databank-c360-env
pip install -r requirements.txt
python -m pipelines.run_pipeline && streamlit run dashboard/APP.py
```

## Architecture

```
xlsx (data/raw/) -> Bronze (CSV+Parquet, data/bronze/) -> Silver/Gold (dbt, DuckDB)
                                                              |
                                                              v
                                              ML (XGBoost + MLflow) -> ml_scores
                                                              |
                                                              v
                                              Dashboard Streamlit (6 pages + admin)
```

Detail complet : [docs/architecture.md](docs/architecture.md).

## Structure du projet

```
config.py                # toutes les constantes (chemins, seuils KPI, MLOps)
src/                      # logger (4 flux), ingestion, lignage, validation, upload
ml/                        # feature store, modele churn XGBoost, drift PSI, evaluate/registry
dbt_project/                # staging (10) -> intermediate (4) -> marts (3 : customer_360, segments, nba)
pipelines/                   # run_pipeline.py (orchestration) + run_ml_pipeline.py (MLOps)
dashboard/                    # app.py + 6 pages + page admin, i18n FR/EN, composants Plotly
tests/                         # pytest : ingestion, validation, features/drift
docs/                           # architecture, dictionnaire de donnees, recommandations, decisions MLOps
```

## Pipeline de donnees

| Couche | Contenu | Erreurs bloquantes |
|---|---|---|
| Bronze | 10 tables xlsx -> CSV + Parquet | fichier/feuille absente, `customer_id` null |
| Silver | 10 `stg_*` + 4 `int_*` (dbt, vues sur Parquet externe) | `dbt run` echoue |
| Gold | `customer_360` (140 lignes), `segments`, `nba` | `dbt test` echoue, `customer_360` != 140 lignes |
| ML | Scoring churn (XGBoost, AUC >= 0.70) dans `ml_scores` | non bloquant -> pipeline `PARTIAL` |

Codes de retour de `pipelines/run_pipeline.py` : `0` SUCCESS, `1` FAILURE
(etape critique), `2` PARTIAL (ML en echec, dashboard quand meme disponible).

## MLOps

Modele de churn XGBoost, validation croisee stratifiee 5-fold, tracking et
Model Registry MLflow (promotion automatique si AUC > champion et >= 0.70,
sinon champion conserve). Detail et limites (petit echantillon, 5 clients en
churn sur 140) : [docs/mlops_decisions.md](docs/mlops_decisions.md).

```bash
mlflow ui --backend-store-uri mlruns   # explorer les runs / versions
python -m pipelines.run_ml_pipeline --skip-training   # reappliquer un rollback
```

## Tests et qualite

```bash
pytest -q          # 15 tests -- donnees synthetiques, aucune dependance au xlsx reel
flake8 .           # 0 erreur (setup.cfg : max-line-length=110)
```

## Documentation

- [docs/architecture.md](docs/architecture.md) — architecture detaillee, ERD, logging, CI/CD
- [docs/data_dictionary.md](docs/data_dictionary.md) — dictionnaire de donnees et justification des seuils KPI
- [docs/business_recommendations.md](docs/business_recommendations.md) — lecture business des indicateurs
- [docs/mlops_decisions.md](docs/mlops_decisions.md) — choix XGBoost, politique de versioning, rollback

---

*dataBank CI — Customer 360 Intelligence Platform · Ibrahima TRAORE, Analytics Engineer*
