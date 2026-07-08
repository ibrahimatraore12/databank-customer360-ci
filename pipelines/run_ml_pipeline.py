"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Orchestration MLOps complete (politique de versioning, voir docs/mlops_decisions.md) :
  1. Charger le champion actuel depuis MLflow Registry (stage=Production)
  2. Detecter le drift PSI entre les nouvelles features et les anciennes
  3. Entrainer XGBoost avec CV 5-fold stratifie
  4. Comparer AUC nouveau vs AUC champion
  5. Si AUC nouveau > AUC champion ET >= AUC_MIN_CHURN -> promouvoir, archiver l'ancien
  6. Sinon -> garder le champion, loguer la decision
  7. Appliquer le champion (nouveau ou ancien) aux 140 clients
  8. Ecrire les scores dans la table DuckDB ml_scores

Code retour : 0 = SUCCESS, 2 = PARTIAL (echec ML, non bloquant pour le dashboard).
"""

import sys

import pandas as pd

from config import EXIT_PARTIAL, EXIT_SUCCESS, FEATURES_SNAPSHOT_PATH
from ml.churn_model import entrainer_churn
from ml.drift import rapport_drift
from ml.evaluate import (
    appliquer_champion,
    charger_champion,
    ecrire_scores,
    enregistrer_et_comparer,
    obtenir_champion_actuel,
)
from ml.features import construire_features
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("run_ml_pipeline", "ml")


@tracer("ML", "PIPELINE", logger)
def run_ml_pipeline(forcer_reentrainement=False):
    avertissements = []

    # 1. Champion actuel
    champion_version, auc_champion = obtenir_champion_actuel()
    log_event(
        logger, "INFO", "ML", "CHAMPION", "champion actuel charge",
        {
            "version": champion_version.version if champion_version else None,
            "auc": auc_champion,
        },
    )

    # 2. Features + detection de drift vs le snapshot precedent
    X, y, customer_ids = construire_features()
    if FEATURES_SNAPSHOT_PATH.exists():
        X_reference = pd.read_parquet(FEATURES_SNAPSHOT_PATH)
        drift = rapport_drift(X_reference, X)
        if drift["drift_detecte"]:
            avertissements.append({
                "type": "drift", "message": "Drift PSI detecte -- reentrainement force",
            })
            forcer_reentrainement = True
    else:
        log_event(logger, "INFO", "ML", "DRIFT", "pas de snapshot anterieur, drift ignore", {})

    # 3. Entrainement (CV 5-fold stratifie)
    modele, auc_nouveau, run_id = entrainer_churn(X, y)
    FEATURES_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    X.to_parquet(FEATURES_SNAPSHOT_PATH, index=False)

    # 4-6. Comparaison et decision de promotion
    decision = enregistrer_et_comparer(run_id, auc_nouveau)
    if not decision["promu"]:
        avertissements.append({"type": "promotion", "message": decision["message"]})
    log_event(logger, "INFO", "ML", "DECISION", decision["message"], decision)

    # 7. Appliquer le champion (nouveau ou ancien) aux clients
    champion = charger_champion()
    df_scores = appliquer_champion(champion, X, customer_ids, decision["version_active"])

    # 8. Ecrire les scores
    ecrire_scores(df_scores)

    log_event(
        logger, "INFO", "ML", "PIPELINE", "pipeline ML termine",
        {
            "auc_nouveau": round(auc_nouveau, 4),
            "version_active": decision["version_active"],
            "n_scores": len(df_scores),
            "avertissements": len(avertissements),
        },
    )
    return {
        "auc_nouveau": auc_nouveau,
        "decision": decision,
        "n_scores": len(df_scores),
        "avertissements": avertissements,
    }


if __name__ == "__main__":
    try:
        resultat = run_ml_pipeline()
        print(
            f"ML OK -- AUC={resultat['auc_nouveau']:.4f} | "
            f"version_active={resultat['decision']['version_active']} | "
            f"scores={resultat['n_scores']}"
        )
        sys.exit(EXIT_SUCCESS)
    except Exception as exc:
        log_event(logger, "ERROR", "ML", "PIPELINE", "echec du pipeline ML", {"erreur": str(exc)})
        print(f"ML PARTIAL -- echec : {exc}", file=sys.stderr)
        sys.exit(EXIT_PARTIAL)
