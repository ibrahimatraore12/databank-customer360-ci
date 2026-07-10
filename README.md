# dataBank CI — Customer 360 Intelligence Platform

![CI/CD](https://github.com/ibrahimatraore12/databank-customer360-ci/actions/workflows/ci_cd.yml/badge.svg)

**Analytics Engineer : Ibrahima TRAORE**

Plateforme d'intelligence client de bout en bout pour dataBank CI : ingestion
d'un classeur Excel, modelisation dbt (Bronze -> Silver -> Gold), enrichissement
et donnees synthetiques calibrees (540 clients), ontologie et Semantic Layer,
scoring de churn en MLOps (XGBoost + MLflow, etude comparative multi-modeles),
serveur MCP, et dashboard Streamlit bilingue FR/EN (7 pages).

**Demo deployee (Cloud Run)** : `https://databank-customer360-ci-264685034714.europe-west9.run.app`
*(deploiement declenche via `bash scripts/deploy.sh` ou le job `deploy` du
CI/CD sur push `main` -- voir [docs/architecture.md](docs/architecture.md#10-docker-et-cicd)
pour la configuration du secret GCP requis.)*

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
python -m src.build_enriched_layer               # Etape 0 : genere data/enriched/ (Mobile Money, Credit Bureau, NBI, 400 synthetiques)
python -m pipelines.run_pipeline && streamlit run dashboard/APP.py
```

## Architecture

```
xlsx (data/raw/, 140 clients) --+--> Bronze (CSV+Parquet) --+
data/enriched/ (Etape 0) -------+                           +--> Silver/Gold (dbt, DuckDB)
                                                                       |
                                                                       v
                                        customer_360 (540 = 140 reels + 400 synthetiques)
                                        5 classes ontologiques, Semantic Layer
                                                                       |
                                     +---------------------------------+--------------------+
                                     v                                                       v
                        ML (XGBoost + MLflow, comparaison A/B)                 mcp_server/ (5 tools, read-only)
                                     |
                                     v
                        Dashboard Streamlit (7 pages + admin, FR/EN)
```

Detail complet : [docs/architecture.md](docs/architecture.md). Vue d'ensemble
narrative de toute la V2 (Etape 0-9) : [docs/submission_writeup.md](docs/submission_writeup.md).

## Structure du projet

```
config.py                # toutes les constantes (chemins, seuils KPI, MLOps, churn enrichi)
src/                      # logger, ingestion, lignage, validation, upload
                          # + data_enrichment.py, synthetic_data_generator.py, build_enriched_layer.py (Etape 0)
ml/                       # data.py, model.py (pipeline standardise) + model_comparison.py (Etape 5)
mcp_server/               # serveur MCP (5 tools, lecture seule) -- voir README_MCP.md
dbt_project/              # staging (14) -> intermediate (4) -> marts (customer_360, ml_features, segments, nba)
                          #   + models/semantic/ (Semantic Layer -- Etape 3)
pipelines/                # run_pipeline.py (orchestration) + run_ml_pipeline.py (MLOps)
dashboard/                # APP.py + 7 pages + page admin, i18n FR/EN, composants Plotly
tests/                    # pytest : ingestion, validation, features/drift
docs/                     # architecture, business understanding, rationale synthetique,
                          #   ERD, model comparison, submission write-up, decisions MLOps
```

## Pipeline de donnees

| Couche | Contenu | Erreurs bloquantes |
|---|---|---|
| Bronze | 10 tables xlsx -> CSV + Parquet | fichier/feuille absente, `customer_id` null |
| Enrichie (Etape 0) | Mobile Money, Credit Bureau, NBI, 400 clients synthetiques -> `data/enriched/` | -- (`src/build_enriched_layer.py`, non bloquant pour Bronze/Silver/Gold reel) |
| Silver | 14 `stg_*` + 4 `int_*` (dbt, vues sur Parquet/CSV externe) | `dbt run` echoue |
| Gold | `customer_360` (540 lignes = 140 reels + 400 synthetiques), `ml_features`, `segments`, `nba` | `dbt test` echoue, `customer_360` != 540 lignes ou != 140 reels |
| ML | Scoring churn (XGBoost, AUC >= 0.70) + etude comparative Scenario A/B | non bloquant -> pipeline `PARTIAL` |

Codes de retour de `pipelines/run_pipeline.py` : `0` SUCCESS, `1` FAILURE
(etape critique), `2` PARTIAL (ML en echec, dashboard quand meme disponible).

## MLOps et etude comparative

Modele champion (production) : XGBoost, validation croisee stratifiee 5-fold,
tracking et Model Registry MLflow (promotion automatique si AUC > champion et
>= 0.70). Detail et limites : [docs/mlops_decisions.md](docs/mlops_decisions.md).

Etude comparative objective (Etape 5) : 6 modeles sur 2 scenarios (140 reels
vs 540 enrichis), rapport genere automatiquement en langage banquier :
[docs/model_comparison.md](docs/model_comparison.md).

```bash
mlflow ui --backend-store-uri mlruns          # explorer les runs / versions
python -m ml.model_comparison                 # relance l'etude comparative + regenere le rapport
python -m pipelines.run_ml_pipeline --skip-training   # reappliquer un rollback
```

## Serveur MCP

`mcp_server/databank_mcp_server.py` expose `customer_360` a un assistant IA
compatible MCP (5 tools en lecture seule). Voir
[mcp_server/README_MCP.md](mcp_server/README_MCP.md) pour la configuration
client et la liste des tools.

```bash
python -m mcp_server.databank_mcp_server      # depuis la racine du projet
```

## Tests et qualite

```bash
pytest -q          # 16 tests -- donnees synthetiques, aucune dependance au xlsx reel
flake8 .           # 0 erreur (setup.cfg : max-line-length=110)
cd dbt_project && dbt test   # 59 tests
```

## Documentation

- [docs/business_understanding.md](docs/business_understanding.md) — contexte metier, parties prenantes, definition du churn
- [docs/synthetic_data_rationale.md](docs/synthetic_data_rationale.md) — justification de chaque variable enrichie/synthetique, limites, validation
- [docs/architecture.md](docs/architecture.md) — architecture detaillee, comparaison Medaillon/Star/Data Vault, ERD, CI/CD
- [docs/erd_diagram.md](docs/erd_diagram.md) — diagramme ERD Mermaid complet
- [docs/model_comparison.md](docs/model_comparison.md) — etude comparative des modeles (genere automatiquement)
- [docs/submission_writeup.md](docs/submission_writeup.md) — synthese complete du livrable, section par section du brief
- [docs/data_dictionary.md](docs/data_dictionary.md) — dictionnaire de donnees et justification des seuils KPI
- [docs/business_recommendations.md](docs/business_recommendations.md) — lecture business des indicateurs
- [docs/mlops_decisions.md](docs/mlops_decisions.md) — choix XGBoost, politique de versioning, rollback

## Questions d'acceptation (FAQ revue)

**Comment lancer le projet en local sans Docker ?**
`pip install -r requirements.txt`, puis `python -m src.build_enriched_layer`
(genere `data/enriched/`), puis `python -m pipelines.run_pipeline`, puis
`streamlit run dashboard/APP.py`. Voir "Demarrage rapide" ci-dessus.

**Pourquoi 540 clients et pas 140 ?** Le dataset reel (140 clients, ~5
churners) est trop petit et trop desequilibre pour entrainer un modele
supervise de facon fiable. 400 clients synthetiques calibres (Bootstrap
metier, jamais SMOTE) portent le dataset a 540, avec un flag `is_synthetic`
permettant de toujours revenir a la population reelle. Justification complete :
[docs/synthetic_data_rationale.md](docs/synthetic_data_rationale.md).

**Les metriques ML annoncees sont-elles fiables ?** Le Scenario B (540
clients) affiche un AUC eleve (jusqu'a 0.97) qui reflete en partie un signal
INJECTE par construction dans les donnees synthetiques -- ce n'est pas une
preuve de performance de production. Le Scenario A (140 reels, AUC 0.86)
est la seule mesure d'un signal entierement reel. Voir
[docs/model_comparison.md](docs/model_comparison.md), section "Pourquoi une
etude comparative".

**Comment verifier que les donnees synthetiques ne biaisent pas les KPIs
affiches ?** Filtrer `is_synthetic = False` dans toute requete sur
`customer_360`. La page dashboard "Recommandations Executives" applique ce
filtre systematiquement ; les 6 autres pages (pre-existantes, non retouchees
dans cette session) ne le font pas encore -- limite documentee dans
[docs/submission_writeup.md](docs/submission_writeup.md).

**Le serveur MCP est-il securise ?** Toute connexion DuckDB qu'il ouvre est
`read_only=True` -- aucune ecriture possible. Voir
[mcp_server/README_MCP.md](mcp_server/README_MCP.md).

**Que faire si `dbt test` echoue apres un changement ?** Verifier que
`data/enriched/` a ete regenere (`python -m src.build_enriched_layer`) avant
`dbt run` -- les 4 nouveaux modeles staging (Etape 0/2) en dependent.

---

*dataBank CI — Customer 360 Intelligence Platform · Ibrahima TRAORE, Analytics Engineer*
