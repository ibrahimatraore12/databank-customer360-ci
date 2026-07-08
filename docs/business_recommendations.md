# Recommandations business — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORE**

Lecture business des indicateurs calcules sur les 140 clients du portefeuille
(chiffres extraits de `customer_360`, `segments` et `nba` -- voir
[data_dictionary.md](data_dictionary.md) pour les definitions).

## 1. Portefeuille

- **Composition** : Mass 84 (60 %), Affluent 32 (23 %), Premier 14 (10 %),
  Youth 10 (7 %). Le portefeuille est concentre sur le segment Mass -- toute
  action a fort volume (onboarding digital, prevention de churn) doit d'abord
  cibler ce segment pour maximiser l'impact.
- **Risque** : 108 clients Low (77 %), 23 Medium (16 %), 9 High (6 %). Base de
  risque globalement saine.

## 2. Retention

- **Taux de churn global : 3.6 %** (5 clients sur 140, inactifs > 60 jours).
  Faible en absolu, mais chaque cas merite une action individuelle vu le
  faible volume -- pas de campagne de masse necessaire, un contact proactif
  cible suffit (voir NBA priorite 3, 5 clients).
- **Delinquance : 3 clients (2.1 %)** avec DPD >= 15 jours. Action de
  recouvrement prioritaire (NBA priorite 1) avant deterioration du dossier.
- **7 reclamations ouvertes** (sur 42 au total, soit 17 % non closes) chez
  7 clients distincts (NBA priorite 2) -- resoudre en priorite : un client
  avec reclamation ouverte cumule un risque de churn et d'image.

## 3. Engagement digital

- **Score digital** : 15 clients (11 %) a 0 canal digital actif, 57 (41 %) a
  1 canal, 54 (39 %) a 2, seulement 14 (10 %) aux 3 canaux. **Marge de
  progression significative** : pres de la moitie du portefeuille (71) n'a
  qu'un seul canal digital actif ou aucun.
  - *Recommandation* : campagne d'onboarding digital ciblee sur les 15 clients
    a 0 canal (NBA priorite 4) -- gain attendu sur le cout de servicing et la
    resilience (moins de dependance au reseau d'agences).

## 4. Cross-sell (moteur NBA)

Repartition des 140 clients par priorite d'action :

| Priorite | Action | Clients |
|---|---|---|
| 1 | Recouvrement (DPD >= 15j) | 3 |
| 2 | Resoudre reclamation ouverte | 7 |
| 3 | Retention (churn + compte actif) | 5 |
| 4 | Onboarding digital (0 canal) | 15 |
| 5 | Cross-sell credit (epargne > revenu, sans pret) | 77 |
| 6 | Cross-sell carte (sans carte) | 11 |
| 7 | Cross-sell offre (receptif, taux d'acceptation >= 50 %) | 7 |
| 8 | Maintenir la relation (RAS) | 15 |

- **77 clients (55 %)** ont une epargne moyenne superieure a leur revenu
  mensuel sans avoir de pret en cours : c'est le plus grand gisement de
  cross-sell credit du portefeuille. A prioriser des que les actions 1-4
  (urgentes) sont traitees.
- **11 clients (8 %)** n'ont aucune carte : opportunite de cross-sell simple
  et rapide a activer.
- **Taux d'acceptation des offres par segment** : Premier (0.4 offre acceptee
  en moyenne) et Mass (0.3) sont plus receptifs que Affluent et Youth (0.2) --
  concentrer les prochaines campagnes d'offres sur Premier et Mass.

## 5. Priorites d'action recommandees (ordre d'execution)

1. Recouvrement des 3 dossiers delinquents (impact direct sur le risque credit).
2. Cloture des 7 reclamations ouvertes (impact retention + image).
3. Contact proactif des 5 clients en risque de churn.
4. Campagne d'onboarding digital pour les 15 clients a 0 canal.
5. Campagne de cross-sell credit sur les 77 clients eligibles (le plus gros
   volume, mais non urgent -- a industrialiser une fois 1-4 traites).
