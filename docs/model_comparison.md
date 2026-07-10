# Étude comparative des modèles de churn

Auteur : Ibrahima TRAORÉ — Analytics Engineer

## Pourquoi une étude comparative plutôt qu'un choix unique

On ne choisit pas un modèle par préférence personnelle : on teste plusieurs
algorithmes sur les mêmes données avec les mêmes métriques, en validation
croisée stratifiée à 5 folds (`StratifiedKFold`, seed=42 pour la reproductibilité),
et on sélectionne objectivement. Deux scénarios sont comparés :

- **Scénario A** : 140 clients réels uniquement — mesure le signal RÉEL,
  mais sur un échantillon petit (22 positifs) à haute variance.
- **Scénario B** : 540 clients (140 réels + 400 synthétiques) — le volume
  permet des modèles plus riches (Random Forest, XGBoost), mais une partie
  du signal appris est INJECTÉE par construction (voir
  `docs/synthetic_data_rationale.md`) : un AUC élevé en Scénario B ne
  prouve pas une performance de production, il prouve que le modèle
  retrouve la règle qui a servi à générer les données synthétiques.

## Résultats (validation croisée 5 folds)

| Scénario | Modèle | AUC (moy ± std) | Recall (moy) | Precision (moy) | F1 (moy) |
|---|---|---|---|---|---|
| A_reel_140 | LogisticRegression | 0.864 ± 0.066 | 0.72 | 0.44 | 0.52 |
| A_reel_140 | DecisionTree | 0.756 ± 0.080 | 0.72 | 0.42 | 0.52 |
| A_reel_140 | GaussianNB | 0.687 ± 0.079 | 0.77 | 0.22 | 0.34 |
| B_enrichi_540 | LogisticRegression | 0.928 ± 0.042 | 0.86 | 0.53 | 0.65 |
| B_enrichi_540 | RandomForest | 0.974 ± 0.015 | 0.74 | 0.91 | 0.81 |
| B_enrichi_540 | XGBoost | 0.964 ± 0.016 | 0.78 | 0.77 | 0.77 |

## Pourquoi le Recall prime sur la Precision en contexte bancaire

Un faux négatif (churner non détecté) coûte un client perdu sans tentative
de rétention. Un faux positif (non-churner classé à risque) coûte un appel
de conseiller « pour rien ». Le premier coût est structurellement plus élevé
que le second — on optimise le Recall en priorité, sans négliger la Precision
(un taux de faux positifs trop élevé use la crédibilité du modèle auprès des
conseillers commerciaux).

## Traduction en impact business (chiffres mesurés, pas d'exemple générique)

Sur 1 client(s) classe(s) HIGH_VALUE_AT_RISK dans ce jeu de test, le modele en detecte 1 correctement (Recall sous-groupe = 100%). Le NBI moyen d'un client Premier etant d'environ 298,685 XOF/an, detecter 1/1 clients a risque represente un NBI potentiellement preservable d'environ 298,685 XOF/an, sous reserve qu'une action de retention reussisse.

## Feature importance (top 5 par modèle)

| Scénario | Modèle | Top 5 features |
|---|---|---|
| A_reel_140 | LogisticRegression | nb_txn_90j=0.7055 | age_ans=0.1291 | dpd_max=0.117 | nb_transactions=0.0959 | tendance_3m_STABLE=0.0719 |
| A_reel_140 | DecisionTree | nb_txn_90j=0.6587 | nb_transactions=0.108 | mobile_money_volume_mensuel_xof=0.1011 | bureau_score=0.0491 | monthly_income_xof=0.0468 |
| A_reel_140 | GaussianNB |  |
| B_enrichi_540 | LogisticRegression | nb_txn_90j=0.4383 | nb_reclamations=0.0941 | nb_transactions=0.0734 | age_ans=0.0594 | dpd_max=0.047 |
| B_enrichi_540 | RandomForest | nb_txn_90j=0.2806 | nb_transactions=0.2519 | nb_reclamations=0.0679 | tendance_3m_HAUSSE=0.062 | nbi_estime_xof=0.0342 |
| B_enrichi_540 | XGBoost | nb_txn_90j=0.4089 | nb_cartes=0.065 | nb_transactions=0.0521 | anciennete_jours=0.0363 | kyc_level_Standard=0.0344 |

## Limites assumées

- L'encodage one-hot de cette étude est calculé une fois sur l'ensemble du
  jeu avant validation croisée (simplification pour une étude comparative,
  documentée dans `ml/model_comparison.py::_encoder_pour_comparaison`) —
  différent du pipeline de production (`ml/data.py`) qui fit strictement
  sur le train pour éviter toute fuite.
- GaussianNB n'expose pas d'importance de feature (pas de coefficient
  linéaire ni d'arbre) — cellule laissée vide intentionnellement.
- Le narratif business ci-dessus est calculé sur UN split 80/20 (28 clients
  de test), pas sur l'ensemble du portefeuille — les volumes absolus sont
  indicatifs, pas des totaux de portefeuille.
