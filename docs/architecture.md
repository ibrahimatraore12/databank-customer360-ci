# Architecture — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORE**

## 1. Vue d'ensemble

Architecture medaillon (Bronze / Silver / Gold) sur DuckDB, orchestree par un
pipeline Python, avec une couche MLOps (MLflow) et un dashboard Streamlit.

```
data/raw/starter_dataset.xlsx (10 feuilles, 140 clients)      data/enriched/ (Etape 0 -- Mobile Money,
        |  src/ingest.py (@tracer BRONZE.INGEST)              Credit Bureau, NBI, 400 synthetiques)
        v                                                              |
data/bronze/*.{csv,parquet} + lineage.json                   src/build_enriched_layer.py
        |  dbt (external_location sur les Parquet Bronze)              |
        v                                                              v
Silver : dbt_project/models/staging (14 vues, dont 4 sur data/enriched/)  ->  intermediate (4 vues agregees/client, reels uniquement)
        |
        v
Gold : dbt_project/models/marts -- customer_360 (540 = 140 reels UNION ALL BY NAME 400 synthetiques,
        |         5 classes ontologiques is_*), ml_features (vue ML dediee), segments, nba
        |
        |  ml/data.py (exclut is_synthetic + colonnes qui definissent churn_flag)
        v
ml/model.py + ml/model_comparison.py (Scenario A n=140 / B n=540) --MLflow--> Model Registry
        |
        v
dashboard/ (Streamlit, 7 pages + admin, FR/EN)     mcp_server/databank_mcp_server.py (5 tools, read-only)
```

Détail complet de l'Étape 0-9 (enrichissement, ontologie, ML, MCP) :
[docs/submission_writeup.md](submission_writeup.md).

## 2. Choix architectural : Médaillon vs Star Schema vs Data Vault

Trois architectures candidates pour la couche analytique d'une plateforme
Customer 360 bancaire. Comparaison sur les critères qui comptent
concrètement pour dataBank CI à ce stade (140-540 clients, une équipe
analytics engineer réduite, un besoin d'auditabilité fort).

| Critère | Médaillon (retenu) | Star Schema (Kimball) | Data Vault |
|---|---|---|---|
| Complexité de mise en œuvre | Faible — 3 couches, logique dans des vues/tables dbt successives | Moyenne — nécessite un modèle dimensionnel dédié (faits/dimensions) en amont | Élevée — hubs/links/satellites, une discipline de modélisation à part entière |
| Traçabilité / lignage | Native (Bronze→Silver→Gold visible à chaque étape, `stg_*` → `int_*` → marts) | Bonne mais le modèle dimensionnel masque le détail brut | Excellente par construction (chaque satellite versionné), mais coûteuse à opérer |
| Vitesse d'itération | Élevée — ajouter une colonne = modifier un modèle SQL | Moyenne — un changement de grain peut casser des faits existants | Faible — ajouter un attribut peut nécessiter un nouveau satellite |
| Adapté à un historique long / évolutif (SCD) | Limité (ce projet ne gère pas les Slowly Changing Dimensions) | Bon (dimensions Type 2 standard) | Excellent (raison d'être du pattern) |
| Coût d'exploitation (équipe, outillage) | Faible — un seul outil (dbt-duckdb), pas d'ETL dédié | Moyen | Élevé — généralement justifié seulement à grande échelle multi-source |
| Adapté à 140-540 clients, 10 tables sources | Oui — proportionné | Sur-dimensionné pour ce volume | Largement sur-dimensionné |

**Décision : Médaillon.** Justification pour dataBank CI à ce stade :

1. **Volume et nombre de sources modestes** (10 tables, 540 lignes client
   au grain final) — Star Schema et Data Vault sont conçus pour des
   volumes et une hétérogénéité de sources bien supérieurs ; leur coût de
   modélisation ne serait pas rentabilisé ici.
2. **Équipe réduite** (1 analytics engineer) — le Médaillon minimise le
   nombre de concepts à maintenir (pas de gestion de clés de substitution,
   pas de SCD, pas de hubs/satellites).
3. **Auditabilité déjà couverte autrement** : ce projet répond au besoin
   de traçabilité par la couche Silver (colonnes `*_source` conservées à
   côté des colonnes corrigées, voir Étape 1) et par le flag
   `is_synthetic`, pas par un pattern Data Vault complet.
4. **Itération rapide nécessaire** : le projet a ajouté 5 sources
   supplémentaires (Mobile Money, Credit Bureau, NBI, synthétique,
   ontologie) en une seule session — un Star Schema aurait demandé de
   retravailler des tables de faits existantes à chaque ajout.

**Quand reconsidérer ce choix** : si dataBank CI multipliait les sources
(10+ systèmes bancaires distincts), avait besoin d'un historique complet
avec audit réglementaire de chaque changement de valeur (Data Vault), ou
si le dashboard BI devait être repris par une équipe non technique
habituée aux schémas en étoile (Star Schema, plus lisible pour des
outils comme Power BI/Tableau branchés directement dessus).

## 3. Modele de donnees (ERD)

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
| Enriched (Etape 0) -> Customers | 1 -> 1 | Mobile Money, Credit Bureau, NBI -- 540 lignes (140 reels + 400 synthetiques) |
| Synthetic Customers (Etape 0d) -> customer_360 | UNION ALL BY NAME | 400 clients, deja au grain client -- voir section 5 |

Diagramme ERD Mermaid complet (10 tables source + couche enrichie) :
[docs/erd_diagram.md](erd_diagram.md).

Tests dbt (`schema.yml`) : `not_null` + `unique` sur toutes les cles primaires,
`relationships` sur les FK ci-dessus. Tests singuliers (`dbt_project/tests/`)
: `customer_360` = 540 lignes dont exactement 140 reels (`is_synthetic=False`),
`days_past_due` dans [0, 30], `recence_jours` >= 0. 59 tests au total (Etape 9).

## 4. Ingestion et lignage (Bronze)

`src/ingest.py` lit les 10 feuilles attendues (`config.TABLES_ATTENDUES`) via
`pandas.ExcelFile`, ecrit CSV + Parquet dans `data/bronze/`, et journalise un
lignage JSON (`src/lineage.py`) : source (feuille xlsx) -> cible (fichier),
nombre de lignes, colonnes. `src/validation.py` separe ensuite erreurs
bloquantes (cles critiques nulles, tables manquantes) et avertissements non
bloquants (valeurs nulles sur colonnes non critiques, ecarts de volumetrie).

## 5. Silver / Gold (dbt)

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

- **Staging** (14 vues) : cast des types, correction des incoherences source
  (Etape 1 : `stg_loans.status` recalcule depuis `days_past_due`,
  `stg_accounts.salary_domiciled_flag` recalcule depuis les transactions
  `salary_credit` reelles -- valeurs brutes conservees sous `*_source` pour
  l'audit). `risk_band` reste recupere tel quel, jamais recalcule (seule
  exception volontaire). 4 nouveaux modeles (Etape 0/2) : `stg_mobile_money`,
  `stg_credit_bureau`, `stg_customer_profitability`, `stg_synthetic_customers`
  (ce dernier deja au grain client, features pre-agregees en Python -- voir
  `docs/synthetic_data_rationale.md`).
- **Intermediate** (4 vues, LEFT JOIN depuis `stg_customers`, clients REELS
  uniquement) : `int_customer_accounts`, `int_customer_activity` (recence +
  `nb_txn_90j` + `tendance_3m` vs `max(txn_datetime)`, pas la date du jour --
  le dataset est un instantane historique), `int_customer_engagement` (score
  digital 0/33/66/99 sur les 3 flags digitaux), `int_customer_credit` (flag de
  delinquance sur DPD >= 15j).
- **Marts** (5 tables/vues) : `customer_360` (540 lignes = 140 reels via les
  4 modeles intermediate `UNION ALL BY NAME` 400 synthetiques deja agreges,
  `churn_flag` enrichi a 4 criteres applique identiquement aux deux
  populations, 5 classes ontologiques `is_*` -- voir Etape 1-3), `ml_features`
  (vue dediee ML, sous-ensemble de colonnes de `customer_360`), `segments`
  (rollup portefeuille), `nba` (moteur de regles Next Best Action, 8 niveaux
  de priorite). Semantic Layer de gouvernance :
  `dbt_project/models/semantic/semantic_definitions.yml` (glossaire des 5
  classes ontologiques) et `semantic_kpis.yml` (KPIs canoniques via
  `exposures:`).

## 6. Logging (4 flux)

`src/logger.py` : `logs/{pipeline,ml,api}_{date}.log` (flux dedies) +
`logs/errors_{date}.log` (miroir de tout ERROR/CRITICAL, tous flux confondus).
`RotatingFileHandler` (10 Mo x 5). `setup_logger()` est un singleton (pas de
handlers dupliques). `@tracer(couche, etape, logger)` logue automatiquement
debut/fin/duree et capture les exceptions.

## 7. Orchestration et etat du pipeline

`pipelines/run_pipeline.py` : `PipelineState` ecrit `logs/pipeline_state.json`
en temps reel a chaque changement d'etape (`run_id`, `statut`, `etape_courante`,
timings, `erreurs`, `avertissements`). Bronze/Silver/Gold bloquants (exit 1) ;
ML non bloquant (exit 2, PARTIAL). Duree totale observee : ~35 s.

## 8. MLOps

Voir [mlops_decisions.md](mlops_decisions.md) pour la justification complete
du modele champion (production). En complement, `ml/model_comparison.py`
(Etape 5) compare objectivement 6 modeles sur 2 scenarios (A : 140 reels,
B : 540 enrichis) via `StratifiedKFold` 5-fold, logue chaque run dans
l'experiment MLflow `databank-churn-model-comparison`, et genere
[docs/model_comparison.md](model_comparison.md) automatiquement.
Resume modele champion : XGBoost + CV stratifiee 5-fold, MLflow Tracking +
Model Registry (stages Production/Archived), comparaison AUC nouveau vs
champion, drift PSI entre executions via un snapshot de features persistant.

## 9. Dashboard et serveur MCP

Streamlit multipage (`dashboard/APP.py` + `pages/01..07,99`, la page 07
"Recommandations Executives" ajoutee a l'Etape 7). i18n FR/EN via
`components/ui.py::t()` (fichiers `i18n/{fr,en}.json`, cles identiques dans les
deux langues). Palette de graphiques Plotly issue de la skill dataviz
(categorielle CVD-safe, sequentielle bleue, divergente bleu/rouge, statuts).
La page Admin (`99_admin.py`) permet l'upload d'un nouveau xlsx (valide via
`src/upload.py`), le lancement du pipeline en sous-processus, et un suivi en
temps reel (logs + `pipeline_state.json`, rafraichis toutes les 2 secondes).

`mcp_server/databank_mcp_server.py` (Etape 6) expose `customer_360` a un
assistant IA compatible MCP via 5 tools en lecture seule (DuckDB
`read_only=True` non negociable) -- voir `mcp_server/README_MCP.md` pour le
detail des tools et la configuration client.

## 10. Docker et CI/CD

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
