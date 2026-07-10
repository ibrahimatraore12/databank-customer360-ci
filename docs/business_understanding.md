# Business Understanding — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORÉ**

## 1. Contexte

dataBank CI est une banque de détail opérant en Côte d'Ivoire (Abidjan,
Bouaké, San Pedro, Korhogo, Yamoussoukro, Daloa). Le portefeuille source
compte 140 clients répartis en 4 segments déclaratifs : Mass (60%),
Affluent (23%), Premier (10%), Youth (7%).

## 2. Problème métier

Deux questions concrètes motivent ce projet :

1. **Quels clients risquent de partir, et pourquoi ?** — sans réponse
   fiable, la banque découvre un départ après coup (compte fermé), jamais
   avant, quand une action de rétention serait encore possible.
2. **Où concentrer l'effort commercial ?** — avec des ressources conseiller
   limitées, cibler les 10 bons clients vaut mieux que contacter les 140
   au hasard.

## 3. Pourquoi ce n'était pas répondable tel quel

Deux blocages techniques, découverts dès l'exploration des données
(voir `notebooks/EDA_dataBank_CI.ipynb`) :

- **Déséquilibre de classes extrême** : la définition de churn la plus
  simple (recence_jours > 60) ne capture que ~5 clients sur 140 (3.6%).
  Un modèle entraîné là-dessus apprend la stratégie triviale "prédire
  non-churn pour tout le monde" — 96.4% d'accuracy, 0% de recall,
  totalement inutile en pratique.
- **Volume insuffisant** : 140 observations est trop peu pour qu'un
  modèle comme XGBoost généralise correctement (règle empirique : 500+
  observations pour ce type d'algorithme).

La réponse à ces deux blocages (label enrichi à 4 critères, enrichissement
synthétique à 540 lignes) est documentée dans
[docs/synthetic_data_rationale.md](synthetic_data_rationale.md) — ce
document-ci reste au niveau métier, pas technique.

## 4. Parties prenantes et usages

| Rôle | Question qu'il/elle se pose | Livrable qui y répond |
|---|---|---|
| Directeur Commercial | Quels VIP sont sur le point de partir ? | Page Rétention, page Recommandations, classe `HIGH_VALUE_AT_RISK` |
| Service Client | Quelles réclamations menacent une relation client ? | Classe `COMPLAINTS_DRIVEN_CHURN_RISK`, tool MCP `get_complaint_analysis` |
| Direction Crédit | Qui cibler pour un nouveau produit de crédit ? | Classe `CROSS_SELL_PRIME_TARGET`, page Opportunités Commerciales |
| Direction Commerciale | Qui convertir en salaire domicilié ? | Classe `SALARY_UPSELL_OPPORTUNITY` |
| Comité de direction | Où en est le portefeuille, que faire dans les 90 jours ? | Page Recommandations Exécutives |
| Analyste / Data Scientist | Le modèle de churn est-il fiable ? | `docs/model_comparison.md`, Scénario A vs B |

## 5. Définition métier du churn (résumé)

Un client est en risque de départ (`churn_flag`) si **au moins un** de ces
4 signaux est présent — chacun validé indépendamment dans la littérature
bancaire, combinés pour capturer un taux réaliste (8-15%, cohérent avec
les références BCEAO 2023 pour la banque de détail ouest-africaine) :

1. Inactivité prolongée (aucune transaction depuis 60+ jours)
2. Insatisfaction cumulée (2+ réclamations ouvertes simultanément)
3. Désengagement progressif (baisse d'activité sur 3 mois + 30j d'inactivité)
4. Hibernation bancaire (zéro canal digital actif + client ancien + quasi
   inactif sur 90 jours)

Définition complète, formule SQL et justification de chaque seuil :
`dbt_project/models/marts/customer_360.sql` (Étape 1) et
`dbt_project/models/semantic/semantic_definitions.yml` (glossaire).

## 6. Ce que ce projet NE répond PAS

- **Causalité** : le modèle identifie une corrélation entre comportement
  et départ, pas une preuve que corriger le comportement empêche le
  départ. Une campagne de rétention doit être testée (A/B test) avant
  d'être généralisée.
- **Performance de production garantie** : les métriques mesurées sur le
  Scénario B (540 clients, dont 400 synthétiques) surestiment
  probablement la performance réelle — voir la limite documentée dans
  `docs/model_comparison.md`. Seul le Scénario A (140 réels) mesure un
  signal entièrement réel, sur un échantillon petit à haute variance.
- **NBI comptable audité** : le NBI utilisé dans ce projet est une
  estimation simplifiée (voir `docs/synthetic_data_rationale.md`), pas un
  chiffre validé par la Direction Financière.
