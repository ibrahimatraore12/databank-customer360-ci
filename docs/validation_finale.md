# Validation finale — Étape 9

**Analytics Engineer : Ibrahima TRAORÉ**

Résultats mesurés au moment de la livraison (seed=42, reproductible).

| Vérification | Commande | Résultat |
|---|---|---|
| Modèles dbt | `dbt run` | 22/22 (18 tables + 4 vues) |
| Tests dbt | `dbt test` | **59/59 PASS** |
| Tests Python | `pytest -q` | **16/16 PASS** |
| Lint | `flake8 .` | **0 erreur** |
| Étude comparative | `python -m ml.model_comparison` | Rapport généré (`docs/model_comparison.md`), 6 runs loggés dans MLflow (`databank-churn-model-comparison`) |
| Serveur MCP | `python -m mcp_server.databank_mcp_server` | Démarrage OK (stdio), 5 tools testés individuellement avec de vraies requêtes DuckDB |

## Chiffres de portefeuille au moment de la livraison

- `customer_360` : 540 lignes (140 réelles + 400 synthétiques)
- Taux de churn : 15.7% (réel) / 10.8% (synthétique) / 12.0% (combiné)
- NBI total (réel, 140 clients) : 20 246 646 XOF/an
- 6 clients `HIGH_VALUE_AT_RISK`, 13 `DIGITALLY_DORMANT_SALARY`,
  0 `COMPLAINTS_DRIVEN_CHURN_RISK` (réel), 83 `CROSS_SELL_PRIME_TARGET`,
  7 `SALARY_UPSELL_OPPORTUNITY`

## Ce qui n'a volontairement pas été fait ce soir

- Pas de `git commit` / `git push` / `bash scripts/deploy.sh` exécutés
  automatiquement — ce sont des actions à impact partagé (historique git
  public, déploiement Cloud Run visible) qui requièrent une confirmation
  explicite avant exécution, quelle que soit l'instruction "aller sans
  s'arrêter" donnée pour le travail de code/documentation. Commandes
  prêtes, il suffit de les valider.
- Pas de filtre `is_synthetic` ajouté aux 6 pages dashboard pré-existantes
  (seule la nouvelle page 07 l'applique) — limite documentée dans
  `docs/submission_writeup.md`, à traiter en priorité dans une prochaine
  session pour éviter que les 6 pages existantes n'affichent des chiffres
  mélangeant réel et synthétique sans le signaler.
