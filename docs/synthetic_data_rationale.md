# Rationale de l'enrichissement de données — dataBank CI

**Analytics Engineer : Ibrahima TRAORÉ**

Ce document justifie CHAQUE variable synthétique ajoutée au dataset,
documente ses limites, et rapporte les métriques de validation mesurées
(pas supposées). Code source : `src/data_enrichment.py`,
`src/synthetic_data_generator.py`, `src/build_enriched_layer.py`.

## 1. Pourquoi enrichir les données — le problème initial

Deux blocages techniques sur le dataset source (140 clients) :

1. **Déséquilibre de classes** : ~5 churners / 140 clients (3.6%) avec la
   définition de churn la plus simple. Un modèle appris là-dessus prédit
   "non-churn" pour tout le monde — 96.4% d'accuracy, 0% de recall,
   inutile en production.
2. **Volume insuffisant pour XGBoost** : 140 observations, en dessous du
   seuil empirique de ~500 pour qu'un modèle de boosting généralise
   correctement plutôt que de mémoriser le bruit.

**Alternative écartée : SMOTE.** Avec seulement ~5 positifs réels, SMOTE
interpolerait entre 5 points dans l'espace des features — aucune
information nouvelle n'est ajoutée, seulement une recombinaison
géométrique de points déjà connus, peu fiable en dessous de ~30 positifs
réels. L'approche retenue (Bootstrap métier) échantillonne depuis des
lois de probabilité définies à partir de connaissance métier explicite
(segments, revenus, personas de risque) — plus contrôlée, plus
documentable pour un auditeur, et permet d'injecter une connaissance
métier (les 4 critères de risque de churn) plutôt qu'une simple
interpolation.

## 2. Couche 1 — Enrichissement des 140 clients réels

Aucun client n'est inventé ici : seuls certains ATTRIBUTS de clients
réels, absents du dataset source, sont estimés.

### 2a. Mobile Money (`mobile_money_enriched.csv`)

**Pourquoi** : `mobile_money_linked` est un booléen (compte lié ou non)
sans mesure d'usage réel. Le volume Mobile Money est un signal
d'engagement digital fort, notamment pour les segments Mass/Youth.

**Décision métier améliorée** : précision du NBA pour les clients
digitaux, ciblage des offres Mobile Money.

**Méthode** : volume mensuel tiré d'une loi normale par segment (Mass
50K±20K, Affluent 150K±50K, Premier 400K±100K, Youth 30K±15K FCFA),
opérateur tiré selon les parts de marché ARTCI 2024 (Orange Money 55%,
MTN MoMo 30%, Wave 15%). Seuls les clients `mobile_money_linked=True`
reçoivent un volume non nul.

**Validation mesurée** : KS-test par segment, tous conformes (p > 0.05).
**Limite et remplacement en production** : en production, remplacer par
un flux API opérateur (Orange Money/MTN/Wave) ou un agrégateur type MFS
Africa — sous consentement client explicite (réglementation CI données
personnelles).

### 2b. Credit Bureau (`credit_bureau_enriched.csv`)

**Pourquoi** : `risk_band` (Low/Medium/High) est une catégorie interne à
3 valeurs. Un score continu 300-850 (échelle FICO adaptée UEMOA) est plus
fin pour distinguer un "Medium" proche de "High" d'un "Medium" proche de
"Low".

**Méthode** : score tiré d'une loi normale conditionnée par `risk_band`
(Low μ=680/σ=60, Medium μ=580/σ=70, High μ=450/σ=80), tronquée à
[300, 850]. Généré EN FONCTION de `risk_band` (source de vérité
existante), jamais l'inverse.

**Validation mesurée** : monotonie Low(677) > Medium(577) > High(473)
respectée ; corrélation de Pearson risk_band/score = -0.724 ; KS-test par
bande conforme.

**Limite assumée** : `bureau_score` étant déduit de `risk_band`, les deux
variables sont mécaniquement corrélées — ne jamais les utiliser comme
deux sources indépendantes pour se "confirmer" mutuellement en ML (fuite
circulaire). En production, remplacer par un appel API CreditInfo CI
(bureau de crédit indépendant), qui romprait cette dépendance.

### 2c. Profitabilité / NBI (`customer_profitability.csv`)

**Pourquoi** : sans rentabilité client, impossible de prioriser la
rétention par impact réel — retenir un client qui coûte plus qu'il ne
rapporte détruit de la valeur.

**Méthode** : DÉTERMINISTE (pas de tirage aléatoire) — formule appliquée
aux vraies données des 140 clients :
`NBI = solde_moyen_90j × 3.5% + nb_txn_annuel_estimé × 500 FCFA + nb_produits × 15 000 FCFA/an`.
`nb_txn_annuel_estimé` est annualisé sur la fenêtre réelle de
transactions.csv (~699 jours, pas exactement 1 an).

**Validation mesurée** : ordre NBI moyen respecté — Premier (446 836) >
Affluent (182 183) > Mass (91 554) > Youth (47 056) FCFA/an. Le segment
Mass, moins profitable par tête, détient 38% du NBI total par volume
(84/140 clients) — "profitable par tête" ≠ "important pour le
portefeuille global".

**Limite assumée** : formule simplifiée — exclut les marges de change,
commissions de service (SMS, virements internationaux), produits
d'assurance/épargne. Indicatif, pas un NBI comptable audité. En
production, remplacer par un calcul issu du système de comptabilité
analytique de la banque.

## 3. Couche 2 — 400 clients synthétiques (`synthetic_customers_400.xlsx`)

### Pourquoi 400 clients, pas 100 ni 1000

- En dessous de 300 : XGBoost reste instable.
- Au-dessus de 1000 : les synthétiques dominent trop les réels, le modèle
  apprendrait principalement le générateur, pas la banque.
- **400 synthétiques + 140 réels = 540, ratio 74.1%/25.9%** — sous le
  seuil de bonne pratique de 80% synthétique maximum.

### Décision d'architecture : génération "top-down"

Alternative écartée : simuler des transactions/réclamations granulaires
et les faire remonter par les mêmes modèles `int_customer_*` que les
clients réels ("bottom-up"). Écartée car elle aurait dupliqué toute
l'architecture Bronze→Silver→Gold pour la seule couche synthétique, avec
un risque de DIVERGENCE si la logique d'agrégation synthétique s'écarte
un jour de la logique dbt réelle (deux implémentations du même concept =
deux sources de vérité, contraire au principe de Semantic Layer).

Retenu : génération directe des features agrégées cibles au niveau
client (`_completer_agregats_depuis_sheets`, miroir documenté des
modèles `int_customer_*`), avec les 9 autres feuilles (Accounts,
Transactions, Cards, Loans, Complaints, Interactions, Offers, Branches,
Channels) DÉRIVÉES de ces agrégats pour rester structurellement
cohérentes (piste d'audit), mais non réinjectées dans le pipeline dbt.

### Distributions cibles et validation mesurée (seed=42)

| Variable | Cible (brief) | Mesuré | KS-test |
|---|---|---|---|
| Segment Mass/Affluent/Premier/Youth | 60/23/10/7% | 61.0/24.2/8.5/6.2% | -- |
| Ville Abidjan/Bouaké/San Pedro/... | 64/11/10/7.9/5/2.1% | 64.2/10.5/10.5/8.8/2.5/3.5% | -- |
| Risk band Low/Medium/High | 77/16/7% | 75.2/16.8/8.0% | -- |
| Genre M/F | 54/46% | 56.0/44.0% | -- |
| Revenu mensuel par segment | μ/σ du brief | -- | p > 0.05 sur les 4 segments (voir tableau ci-dessous) |

| Segment | n synth | n réel | KS stat | p-value |
|---|---:|---:|---:|---:|
| Mass | 244 | 84 | 0.111 | 0.386 |
| Affluent | 97 | 32 | 0.164 | 0.465 |
| Premier | 34 | 14 | 0.261 | 0.429 |
| Youth | 25 | 10 | 0.360 | 0.265 |

**Nuance méthodologique répétée dans tout le projet** : les KS-tests
ci-dessus valident que le GÉNÉRATEUR produit ce qui a été spécifié (non-
régression d'implémentation), pas un réalisme absolu contre une vérité
terrain — les échantillons Premier (n=34) et Youth (n=25) sont trop
petits pour une vraie puissance statistique. Assumé et documenté plutôt
que présenté comme une preuve définitive.

**Taux de churn synthétique** : cible 8-12%, réalisé **10.75%** — dans la
fourchette. Calibré sur 2 étapes : (1) 4 personas de risque avec
probabilité de churn conditionnelle (High risk_band 25%, réclamation+
sentiment négatif 35%, hibernation digitale 60%, Premier sans app 15%),
(2) label tiré puis features comportementales générées EN FONCTION du
label (pas l'inverse) pour garantir un signal exploitable par un modèle
supervisé.

### Limite majeure à assumer

Parce que les features comportementales sont générées conditionnellement
au label churn, un modèle entraîné sur les 400 synthétiques apprend en
partie la règle injectée par construction, pas un signal découvert sur le
terrain. Un AUC élevé sur le Scénario B (voir `docs/model_comparison.md`)
valide la cohérence interne du générateur, PAS une performance de
production. C'est pourquoi le Scénario A (140 réels uniquement) reste la
seule mesure du signal réellement présent chez dataBank CI.

### Marqueur d'auditabilité

`is_synthetic=True` sur toutes les lignes générées (feuille Customers de
`synthetic_customers_400.xlsx`, et répercuté dans `customer_360.is_synthetic`
après union dbt) — permet de séparer réel/synthétique à tout moment,
filtre obligatoire pour toute analyse destinée à un audit ou une décision
de production (voir `docs/business_understanding.md`, section 6).

## 4. Comment remplacer chaque couche en production réelle

| Couche synthétique | Remplacement production |
|---|---|
| Mobile Money | API opérateur (Orange Money/MTN/Wave) ou agrégateur MFS Africa |
| Credit Bureau | API CreditInfo CI (bureau de crédit indépendant) |
| NBI | Système de comptabilité analytique de la banque |
| 400 clients synthétiques | Croissance organique du portefeuille réel (attendre plus de données) OU SMOTE une fois 30+ churners réels observés |
