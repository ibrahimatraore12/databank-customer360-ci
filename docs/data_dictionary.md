# Dictionnaire de donnees — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORE**

## 1. Tables source (Bronze)

| Table | Grain | Lignes | Cle(s) | Notes |
|---|---|---|---|---|
| Customers | 1 client | 140 | `customer_id` | `risk_band`, `segment` sont la source de verite |
| Accounts | 1 compte | 190 | `account_id` | FK `customer_id`, `branch_id` |
| Transactions | 1 transaction | 4 419 | `txn_id` | FK `account_id`, `customer_id`, `channel_id` |
| Loans | 1 pret | 34 | `loan_id` | FK `customer_id` ; `days_past_due` in [0, 30] |
| Cards | 1 carte | 98 | `card_id` | FK `customer_id`, `account_id` |
| Branches | 1 agence | 8 | `branch_id` | dimension |
| Channels | 1 canal | 7 | `channel_id` | dimension (`channel_group` : Physical/Digital/Service/Partner/Payment) |
| Interactions | 1 interaction | 194 | `interaction_id` | FK `customer_id` |
| Complaints | 1 reclamation | 42 | `complaint_id` | FK `customer_id` ; `closed_date` nullable (reclamation ouverte) |
| Offers | 1 offre | 130 | `offer_id` | FK `customer_id` |

## 2. Marts Gold

### `customer_360` (140 lignes, 1 par client)

Denormalisation complete : profil (`stg_customers`), position financiere
(`int_customer_accounts`), activite (`int_customer_activity`), engagement
(`int_customer_engagement`), credit (`int_customer_credit`). Colonnes derivees
cles :

| Colonne | Definition |
|---|---|
| `age_ans` | `date_diff('year', date_of_birth, date_snapshot)` |
| `anciennete_jours` | anciennete depuis `onboarding_date` vs `date_snapshot` |
| `recence_jours` | jours depuis la derniere transaction, vs `date_snapshot` (= `max(txn_datetime)` observe, **pas** la date du jour -- dataset historique statique) |
| `churn_flag` | `recence_jours > 60` |
| `score_digital` | 0/33/66/99 selon le nombre de canaux digitaux actifs (mobile app, internet banking, mobile money) |
| `flag_risque_delinquance` | `dpd_max >= 15` |

### `segments` (rollup par segment declaratif)

KPIs agreges par `segment` (Mass/Premier/Youth/Affluent) : `taux_churn_pct`,
`taux_delinquance_pct`, `score_digital_moyen`, `taux_clients_avec_reclamation_pct`.

### `nba` (1 recommandation par client)

Moteur a regles priorisees (1 = plus urgent, 8 = aucune action prioritaire).
Voir [business_recommendations.md](business_recommendations.md) pour la
repartition observee.

## 3. Justification des seuils KPI (`config.py`)

| Constante | Valeur | Justification (EDA sur le dataset reel) |
|---|---|---|
| `CHURN_RECENCY_SEUIL` | 60 jours | `recence_jours` observe : min 0, mediane 8, moyenne 16.9, 75e percentile 23, max 124. Un seuil a 60j isole la queue de distribution (5 clients / 140, soit 3.6 %) sans capturer le comportement normal (75 % des clients sous 23 jours). |
| `DELINQUENCY_DPD_SEUIL` | 15 jours | `days_past_due` observe sur les 34 prets : mediane 0, moyenne 4.3, max 30. Un seuil a 15j (mi-parcours de la plage observee) isole 3 prets/34 clairement en retard, sans etre trop agressif sur les retards ponctuels (`Watchlist` vs `Delinquent`). |
| `DRIFT_PSI_SEUIL` | 0.2 | Seuil standard de l'industrie (PSI < 0.1 stable, 0.1-0.2 a surveiller, > 0.2 drift significatif). |
| `SCORE_DIGITAL_SEUILS` | [0, 33, 66, 99] | Mapping lineaire du nombre de canaux digitaux actifs (0 a 3 : mobile app, internet banking, mobile money) sur une echelle 0-99 lisible au dashboard. Observe : 15 clients a 0 canal, 57 a 1, 54 a 2, 14 aux 3. |
| `AUC_MIN_CHURN` | 0.70 | Seuil minimum standard pour un modele de classification binaire exploitable en production ; voir [mlops_decisions.md](mlops_decisions.md) pour la performance reelle obtenue (AUC = 0.76). |
