# Submission Write-up — Analytics Engineer Challenge (Artefact CI)

**Analytics Engineer : Ibrahima TRAORÉ**

Ce document résume ce qui a été livré, section par section du brief, avec
les chiffres mesurés et les liens vers le détail technique. Il ne
duplique pas les autres documents — il les indexe.

## EDA — biais, insuffisances, incohérences

`notebooks/EDA_dataBank_CI.ipynb` section 12 (ajoutée après la V1) audite
systématiquement : incohérences dans les données source (au-delà des 2
déjà corrigées en Étape 1 — un scan de 12 contraintes chronologiques/
référentielles n'en trouve aucune autre), insuffisances ayant motivé
l'enrichissement (3.6% de churners, échantillons Premier/Youth <30),
et biais introduits PAR l'enrichissement lui-même (signal injecté dans
le label synthétique, circularité bureau_score/risk_band, agrégation
Simpson-like sur le NBI, classes ontologiques trop larges). Erreur
corrigée au passage : le code citait "9 prêts incohérents" (chiffre
d'exemple du brief recopié sans vérification) — le chiffre réel mesuré
est **8**.

## Résumé en une phrase

Une plateforme Customer 360 bancaire complète (Bronze→Silver→Gold sur
dbt-duckdb), enrichie de 400 clients synthétiques calibrés (churn 8-12%)
pour rendre le ML entraînable, structurée par une ontologie à 5 classes
et un Semantic Layer, comparée objectivement sur 2 scénarios (données
réelles vs enrichies), exposée à un dashboard exécutif bilingue et à un
serveur MCP — chaque affirmation de ce document est vérifiable en
relançant `dbt test` (59/59), `pytest` (16/16) et `flake8` (0 erreur).

## Ce qui existait déjà (non refait)

Architecture médaillon Bronze/Silver/Gold, 10 staging + 4 intermediate +
3 marts (48/48 tests), `customer_360` (140 lignes avant cette session),
XGBoost + MLflow, dashboard Streamlit 6 pages EN/FR sur Cloud Run,
CI/CD GitHub Actions.

## Étape 0 — Enrichissement des données

- **0a-0c** (140 clients réels) : Mobile Money, Credit Bureau, NBI —
  fonctions génériques dans `src/data_enrichment.py`.
- **0d** (400 clients synthétiques) : Bootstrap métier top-down,
  `src/synthetic_data_generator.py`. Taux de churn réalisé **10.75%**
  (cible 8-12%). Alternative SMOTE écartée et justifiée.
- **Orchestration** : `src/build_enriched_layer.py` applique 0a-0c aux
  deux populations (140+400) pour éviter des colonnes enrichies NULL à
  74%.
- Détail complet, chaque variable justifiée, KS-tests, limites de
  production : [docs/synthetic_data_rationale.md](synthetic_data_rationale.md).

## Étape 1 — Corrections données

- `stg_loans.sql` : `status` recalculé depuis `days_past_due` (8 prêts
  corrigés), valeur source conservée (`status_source`).
- `stg_accounts.sql` : `salary_domiciled_flag` recalculé depuis les
  transactions `salary_credit` réelles.
- `churn_flag` enrichi à 4 critères (recence/réclamations/tendance/
  hibernation) dans `customer_360.sql`, appliqué identiquement aux 2
  populations. Taux mesuré : 15.7% (140 réels), 10.8% (400 synthétiques),
  12.0% (540 combinés).
- Bug rencontré et corrigé : fenêtre `tendance_3m` initiale à 30 jours
  trop bruitée (19.3% de faux positifs) → élargie à 90 jours + garde de
  volume minimum → 15.7%.

## Étape 2 — Intégration dbt

- 4 nouveaux modèles staging (`stg_mobile_money`, `stg_credit_bureau`,
  `stg_customer_profitability`, `stg_synthetic_customers`).
- `customer_360.sql` restructuré : `UNION ALL BY NAME` (pas positionnel)
  entre les 140 réels (via les modèles `int_customer_*`) et les 400
  synthétiques (déjà agrégés). **540 lignes finales**, `is_synthetic`
  comme flag de filtrage partout.

## Étape 3 — Ontologie & Semantic Layer

5 classes ontologiques matérialisées dans `customer_360.sql`
(`is_high_value_at_risk`, `is_digitally_dormant_salary`,
`is_complaints_driven_churn_risk`, `is_cross_sell_prime_target`,
`is_salary_upsell_opportunity`), documentées dans
`models/semantic/semantic_definitions.yml` (glossaire narratif) et
`models/marts/schema.yml` (doc dbt testée). KPIs canoniques via
`exposures:` dans `semantic_kpis.yml`. dbt Semantic Layer natif
(MetricFlow) explicitement écarté et justifié (coût d'infrastructure).

Comparaison Médaillon vs Star Schema vs Data Vault :
[docs/architecture.md](architecture.md#2-choix-architectural--médaillon-vs-star-schema-vs-data-vault).
Diagramme ERD complet : [docs/erd_diagram.md](erd_diagram.md).

## Étape 4 — Pipeline ML standardisé

`ml/data.py` (`load_data(use_synthetic=...)`, `get_X_y`, `split_data`,
`preprocess_data`) et `ml/model.py`, avec exclusion documentée de 2
familles de fuites : fuite de label (`recence_jours`) et biais
méthodologique (`is_synthetic`). Nouveau mart `ml_features.sql` (Gold
dédié ML, sous-ensemble de `customer_360`).

## Étape 5 — Étude comparative des modèles

`ml/model_comparison.py` : Scénario A (140 réels — LogisticRegression,
DecisionTree, GaussianNB) vs Scénario B (540 enrichis — LogisticRegression,
RandomForest, XGBoost), `StratifiedKFold` 5-fold, logué dans MLflow
(`databank-churn-model-comparison`), rapport généré automatiquement :
[docs/model_comparison.md](model_comparison.md).

| Scénario | Meilleur AUC | Modèle |
|---|---:|---|
| A (140 réels) | 0.864 | LogisticRegression |
| B (540 enrichis) | 0.974 | RandomForest |

Lecture correcte obligatoire : le saut A→B reflète en partie un signal
INJECTÉ par construction (features synthétiques générées conditionnellement
au label) — voir la limite documentée en détail dans le rapport.

## Étape 6 — Serveur MCP

`mcp_server/databank_mcp_server.py` (renommé depuis `mcp/` — collision de
nom avec le SDK installé, voir `mcp_server/README_MCP.md`), 5 tools en
lecture seule (DuckDB `read_only=True`), testés individuellement avec de
vraies requêtes sur les 540 clients.

## Étape 7 — Dashboard Recommandations Exécutives

`dashboard/pages/07_📋_Recommandations_Exécutives.py` — KPIs RAG, 5
recommandations chiffrées (issues de l'ontologie, chiffres mesurés en
direct, pas d'exemples génériques), feuille de route 90 jours. Testé
headless via `streamlit.testing.v1.AppTest` (FR+EN, aucune exception) en
l'absence d'outil de capture d'écran dans cet environnement.

## Étape 8 — Livrables

[docs/business_understanding.md](business_understanding.md),
[docs/synthetic_data_rationale.md](synthetic_data_rationale.md),
[docs/architecture.md](architecture.md) (enrichi),
[docs/erd_diagram.md](erd_diagram.md),
[docs/model_comparison.md](model_comparison.md) (généré),
ce document, [README.md](../README.md) (enrichi).

## Étape 9 — Validation finale

| Vérification | Résultat |
|---|---|
| `dbt test` | 59/59 PASS |
| `pytest` | 16/16 PASS |
| `flake8` | 0 erreur |
| `python -m ml.model_comparison` | rapport généré, MLflow loggé |
| `python -m mcp_server.databank_mcp_server` | démarrage OK (stdio) |

Détail : [docs/validation_finale.md](validation_finale.md).

## Limites générales assumées (résumé)

1. AUC élevé en Scénario B ≠ performance de production (signal en partie injecté).
2. NBI = formule simplifiée, indicative, pas comptable.
3. Bureau score déduit de risk_band — jamais utilisable comme variable indépendante.
4. Les 6 pages dashboard pré-existantes n'ont pas encore de filtre
   `is_synthetic` global (seule la nouvelle page 07 l'applique) — dette
   technique identifiée, pas corrigée dans cette session.
5. `_completer_agregats_depuis_sheets` (Python) duplique en miroir la
   logique des modèles dbt `int_customer_*` (SQL) pour la couche
   synthétique — risque de divergence assumé et documenté si l'un des
   deux change sans mettre à jour l'autre.
