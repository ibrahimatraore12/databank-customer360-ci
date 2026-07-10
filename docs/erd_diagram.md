# Diagramme ERD — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORÉ**

Diagramme complet : les 10 tables Bronze source, la couche enrichie
(Étape 0), et les marts Gold (`customer_360`, `ml_features`). Rendu
GitHub-natif (Mermaid).

```mermaid
erDiagram
    CUSTOMERS ||--o{ ACCOUNTS : "possede (1-2)"
    CUSTOMERS ||--o{ TRANSACTIONS : "effectue"
    CUSTOMERS ||--o| LOANS : "souscrit (0-1)"
    CUSTOMERS ||--o{ CARDS : "detient"
    CUSTOMERS ||--o{ INTERACTIONS : "a"
    CUSTOMERS ||--o{ COMPLAINTS : "depose"
    CUSTOMERS ||--o{ OFFERS : "recoit"
    BRANCHES ||--o{ CUSTOMERS : "sert (primary_branch_id)"
    CHANNELS ||--o{ TRANSACTIONS : "route (channel_id)"

    CUSTOMERS ||--|| MOBILE_MONEY_ENRICHED : "enrichi par (Etape 0a)"
    CUSTOMERS ||--|| CREDIT_BUREAU_ENRICHED : "enrichi par (Etape 0b)"
    CUSTOMERS ||--|| CUSTOMER_PROFITABILITY : "enrichi par (Etape 0c)"

    SYNTHETIC_CUSTOMERS ||--|| MOBILE_MONEY_ENRICHED : "enrichi par (memes fonctions)"
    SYNTHETIC_CUSTOMERS ||--|| CREDIT_BUREAU_ENRICHED : "enrichi par (memes fonctions)"
    SYNTHETIC_CUSTOMERS ||--|| CUSTOMER_PROFITABILITY : "enrichi par (memes fonctions)"

    CUSTOMERS ||--|| CUSTOMER_360 : "UNION ALL BY NAME (140 reels)"
    SYNTHETIC_CUSTOMERS ||--|| CUSTOMER_360 : "UNION ALL BY NAME (400 synthetiques)"
    CUSTOMER_360 ||--|| ML_FEATURES : "sous-ensemble colonnes"

    CUSTOMERS {
        string customer_id PK
        string full_name
        string segment "Mass/Affluent/Premier/Youth"
        string risk_band "Low/Medium/High -- source de verite"
        string primary_branch_id FK
        int monthly_income_xof
        bool mobile_app_active
        bool internet_banking_active
        bool mobile_money_linked
    }

    ACCOUNTS {
        string account_id PK
        string customer_id FK
        string account_type
        int avg_balance_90d_xof
        bool salary_domiciled_flag "recalcule Etape 1, source conservee"
    }

    TRANSACTIONS {
        string txn_id PK
        string account_id FK
        string customer_id FK
        string channel_id FK
        datetime txn_datetime
        string txn_type
        int amount_xof
        string direction "IN/OUT"
    }

    LOANS {
        string loan_id PK
        string customer_id FK
        int days_past_due
        string status "recalcule Etape 1 depuis DPD, source conservee"
    }

    CARDS {
        string card_id PK
        string customer_id FK
        string account_id FK
        string status
    }

    BRANCHES {
        string branch_id PK
        string city
        string branch_type
    }

    CHANNELS {
        string channel_id PK
        string channel_group
    }

    INTERACTIONS {
        string interaction_id PK
        string customer_id FK
        string sentiment
        bool resolved_flag
    }

    COMPLAINTS {
        string complaint_id PK
        string customer_id FK
        string category
        string status "Open/Closed"
        string severity
    }

    OFFERS {
        string offer_id PK
        string customer_id FK
        string offer_type
        bool accepted_flag
    }

    MOBILE_MONEY_ENRICHED {
        string customer_id PK_FK "Etape 0a -- 540 lignes (140+400)"
        string mobile_money_provider
        int mobile_money_volume_mensuel_xof
        bool is_synthetic
    }

    CREDIT_BUREAU_ENRICHED {
        string customer_id PK_FK "Etape 0b -- 540 lignes (140+400)"
        int bureau_score "300-850, deduit de risk_band"
        bool is_synthetic
    }

    CUSTOMER_PROFITABILITY {
        string customer_id PK_FK "Etape 0c -- 540 lignes (140+400)"
        int nbi_estime_xof "deterministe, formule NBI"
        bool is_synthetic
    }

    SYNTHETIC_CUSTOMERS {
        string customer_id PK "Etape 0d -- 400 lignes, C0141-C0540"
        string segment
        string risk_band
        int recence_jours "pre-agrege en Python, miroir int_customer_activity"
        int score_digital "calcule, pas simule (formule identique dbt)"
        bool is_synthetic "toujours True"
    }

    CUSTOMER_360 {
        string customer_id PK "540 = 140 reels + 400 synthetiques"
        bool churn_flag "4 criteres, meme formule pour les 2 populations"
        bool is_high_value_at_risk "classe ontologique 1/5"
        bool is_digitally_dormant_salary "classe ontologique 2/5"
        bool is_complaints_driven_churn_risk "classe ontologique 3/5"
        bool is_cross_sell_prime_target "classe ontologique 4/5"
        bool is_salary_upsell_opportunity "classe ontologique 5/5"
        bool is_synthetic
    }

    ML_FEATURES {
        string customer_id PK
        bool churn_flag "target"
        bool is_synthetic "exclu des features -- voir ml/data.py"
    }
```

## Notes de lecture

- **`||--o{`** : un client peut avoir zéro, un ou plusieurs enregistrements
  (ex : Transactions). **`||--o|`** : au plus un (ex : Loans — au plus un
  prêt par client dans ce dataset). **`||--||`** : exactement un
  (enrichissements Étape 0, un enregistrement par client).
- Toutes les jointures vers `CUSTOMER_360` depuis `CUSTOMERS`/`SYNTHETIC_CUSTOMERS`
  sont des **`UNION ALL BY NAME`** (pas un JOIN classique) — les deux
  populations sont combinées ligne à ligne, pas mises en relation par clé
  étrangère. Voir `dbt_project/models/marts/customer_360.sql` (Étape 2).
- Les entités `MOBILE_MONEY_ENRICHED`, `CREDIT_BUREAU_ENRICHED` et
  `CUSTOMER_PROFITABILITY` sont chacune reliées à la fois à `CUSTOMERS`
  et `SYNTHETIC_CUSTOMERS` : les mêmes fonctions Python d'enrichissement
  (`src/data_enrichment.py`) sont appliquées aux deux populations pour
  éviter des colonnes NULL à 74% chez les clients synthétiques (voir
  `docs/synthetic_data_rationale.md`).
