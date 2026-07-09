# Architecture — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORE**

## 1. Vue d'ensemble

Architecture medaillon (Bronze / Silver / Gold) sur DuckDB, orchestree par un
pipeline Python, avec une couche MLOps (MLflow) et un dashboard Streamlit.

```
data/raw/starter_dataset.xlsx (10 feuilles)
        |  src/ingest.py (@tracer BRONZE.INGEST)
        v
data/bronze/*.{csv,parquet} + lineage.json
        |  dbt (external_location sur les Parquet Bronze)
        v
Silver : dbt_project/models/staging (10 vues)  ->  intermediate (4 vues agregees/client)
        |
        v
Gold : dbt_project/models/marts (3 tables) -- customer_360 (140), segments, nba
        |                                            |
        |  ml/features.py (exclut les colonnes       |
        |  qui definissent churn_flag)                |
        v                                            v
ml/churn_model.py (XGBoost, CV 5-fold) --MLflow--> Model Registry (Production/Archived)
        |
        v
main_ml.ml_scores (DuckDB)
        |
        v
dashboard/ (Streamlit, 6 pages + admin, FR/EN)
```

## 2. Modele de donnees (ERD)

Architecture en etoile, `Customers` au centre. Toutes les jointures de
`customer_360` sont des **LEFT JOIN** sur `customer_id` (regle stricte : un
INNER JOIN perdrait les clients sans pret, sans reclamation, etc.).

| Relation | Cardinalite | Observe |
|---|---|---|
| Customers -> Accounts | 1 -> (1 ou 2) | 190 comptes / 140 clients |
| Customers -> Transactions | 1 -> (0..N) | 4 419 transactions, tous les clients actifs |
| Customers -> Loans | 1 -> (0 ou 1) | 34 prets (24.3 % des clients) |
| Customers -> Cards | 1 -> (0..N) | 98 cartes (70 % des clients) |
| Customers -> Interactions | 1 -> (0..N) | 194 interactions (71 % des clients) |
| Customers -> Complaints | 1 -> (0..N) | 42 reclamations (30 % des clients) |
| Customers -> Offers | 1 -> (0..N) | 130 offres (93 % des clients) |
| Branches -> Customers | 1 -> N | FK `primary_branch_id` |
| Channels -> Transactions | 1 -> N | FK `channel_id` |

Tests dbt (`schema.yml`) : `not_null` + `unique` sur toutes les cles primaires,
`relationships` sur les 9 FK ci-dessus. Tests singuliers (`dbt_project/tests/`)
: `customer_360` = 140 lignes, `days_past_due` dans [0, 30], `recence_jours` >= 0.

## 3. Ingestion et lignage (Bronze)

`src/ingest.py` lit les 10 feuilles attendues (`config.TABLES_ATTENDUES`) via
`pandas.ExcelFile`, ecrit CSV + Parquet dans `data/bronze/`, et journalise un
lignage JSON (`src/lineage.py`) : source (feuille xlsx) -> cible (fichier),
nombre de lignes, colonnes. `src/validation.py` separe ensuite erreurs
bloquantes (cles critiques nulles, tables manquantes) et avertissements non
bloquants (valeurs nulles sur colonnes non critiques, ecarts de volumetrie).

## 4. Silver / Gold (dbt)

dbt-duckdb lit les Parquet Bronze **directement en externe** (pas de chargement
intermediaire) via `sources.yml` :

```yaml
meta:
  external_location: "{{ env_var('BRONZE_DIR', var('bronze_dir')) }}/{name}.parquet"
```

Le `env_var()` doit etre dans le template que **dbt** rend lui-meme
(`external_location`), pas dans une valeur de `vars:` -- sinon dbt-duckdb
applique sa propre substitution `{name}` sur un texte contenant encore des
`{{ }}` litteraux, ce qui casse le SQL compile (piege rencontre et corrige
pendant le developpement).

- **Staging** (10 vues) : cast des types, aucune logique metier. `risk_band`
  est recupere tel quel depuis `stg_customers`, jamais recalcule.
- **Intermediate** (4 vues, LEFT JOIN depuis `stg_customers`) : `int_customer_accounts`,
  `int_customer_activity` (recence vs `max(txn_datetime)`, pas la date du jour --
  le dataset est un instantane historique), `int_customer_engagement` (score
  digital 0/33/66/99 sur les 3 flags digitaux), `int_customer_credit` (flag de
  delinquance sur DPD >= 15j).
- **Marts** (3 tables) : `customer_360` (grain client), `segments` (rollup
  portefeuille), `nba` (moteur de regles Next Best Action, 8 niveaux de priorite).

## 5. Logging (4 flux)

`src/logger.py` : `logs/{pipeline,ml,api}_{date}.log` (flux dedies) +
`logs/errors_{date}.log` (miroir de tout ERROR/CRITICAL, tous flux confondus).
`RotatingFileHandler` (10 Mo x 5). `setup_logger()` est un singleton (pas de
handlers dupliques). `@tracer(couche, etape, logger)` logue automatiquement
debut/fin/duree et capture les exceptions.

## 6. Orchestration et etat du pipeline

`pipelines/run_pipeline.py` : `PipelineState` ecrit `logs/pipeline_state.json`
en temps reel a chaque changement d'etape (`run_id`, `statut`, `etape_courante`,
timings, `erreurs`, `avertissements`). Bronze/Silver/Gold bloquants (exit 1) ;
ML non bloquant (exit 2, PARTIAL). Duree totale observee : ~35 s.

## 7. MLOps

Voir [mlops_decisions.md](mlops_decisions.md) pour la justification complete.
Resume : XGBoost + CV stratifiee 5-fold, MLflow Tracking + Model Registry
(stages Production/Archived), comparaison AUC nouveau vs champion, drift PSI
entre executions via un snapshot de features persistant.

## 8. Dashboard

Streamlit multipage (`dashboard/APP.py` + `pages/01..06,99`). i18n FR/EN via
`components/ui.py::t()` (fichiers `i18n/{fr,en}.json`, cles identiques dans les
deux langues). Palette de graphiques Plotly issue de la skill dataviz
(categorielle CVD-safe, sequentielle bleue, divergente bleu/rouge, statuts).
La page Admin (`99_admin.py`) permet l'upload d'un nouveau xlsx (valide via
`src/upload.py`), le lancement du pipeline en sous-processus, et un suivi en
temps reel (logs + `pipeline_state.json`, rafraichis toutes les 2 secondes).

## 9. Docker et CI/CD

`Dockerfile` (python:3.11.9-slim) genere `dbt_project/profiles.yml` depuis le
`.example` committe (jamais de profil reel dans l'image). `docker-compose.yml`
: le service `pipeline` s'execute avant `dashboard`
(`depends_on: service_completed_successfully`) ; un wrapper shell traduit le
code retour 2 (PARTIAL) en 0 pour que le dashboard demarre quand meme, tout en
laissant le code 1 (FAILURE) bloquer le demarrage. `data/`, `logs/`, `mlruns/`
sont montes en volumes, jamais integres a l'image.

`.github/workflows/ci_cd.yml` : job `ci` (lint, tests, `dbt parse`, build
Docker) sur chaque push/PR -- c'est ce job que suit le badge du README, il ne
depend d'aucun secret. Job `deploy` (push sur `main` uniquement) : build/push
vers Artifact Registry puis deploiement Cloud Run, gate derriere le secret
`GCP_SA_KEY` -- s'il est absent, le job se termine proprement (skip, pas
d'echec) plutot que de faire echouer le badge.

### Limite connue : persistance sur Cloud Run

Le pipeline ecrit dans `data/databank.duckdb`, `logs/` et `mlruns/` sur disque
local -- adapte a `docker-compose` (volumes montes depuis l'hote) mais
**ephemere sur Cloud Run** (pas de disque persistant entre revisions/redemarrages
a froid). Pour une mise en production reelle sur Cloud Run, remplacer par :
un montage de volume Cloud Storage (FUSE, Cloud Run gen2), ou un backend
manage (BigQuery/Cloud SQL pour le Gold, un tracking MLflow distant). Hors
perimetre de ce portfolio -- documente ici pour la suite.

### Configurer le secret GitHub pour le deploiement Cloud Run

1. Creer un compte de service GCP avec les roles `Cloud Run Admin`,
   `Artifact Registry Writer`, `Service Account User`.
2. Generer une cle JSON, la coller dans le secret GitHub `GCP_SA_KEY`
   (Settings > Secrets and variables > Actions > Secrets).
3. Definir les variables de repo (onglet Variables, non secretes) :
   `GCP_PROJECT_ID`, `GCP_REGION` (ex. `europe-west9`), `CLOUD_RUN_SERVICE_NAME`.
4. Pousser sur `main` : le job `deploy` construit l'image, la pousse sur
   Artifact Registry, et deploie sur Cloud Run.
