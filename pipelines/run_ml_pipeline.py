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

--skip-training : n'entraine rien, ne fait que reappliquer le champion actuel
du Registry aux clients et reecrire ml_scores. Utilise apres un rollback
manuel (mlflow models transition ... --stage Production).

Code retour : 0 = SUCCESS, 2 = PARTIAL (echec ML, non bloquant pour le dashboard).
"""

import argparse
import sys

import mlflow
import pandas as pd

from config import EXIT_PARTIAL, EXIT_SUCCESS, FEATURES_SNAPSHOT_PATH, MLFLOW_TRACKING_URI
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


def _reappliquer_champion_sans_entrainement(X, customer_ids):
    # Rollback : ne touche ni au training ni au Registry, reapplique juste
    # le champion actuel (deja repositionne manuellement en Production).
    # Rollback: touches neither training nor the Registry, just reapplies
    # the current champion (already manually put back into Production).
    champion_version, auc_champion = obtenir_champion_actuel()
    champion = charger_champion()
    version_active = champion_version.version if champion_version else None

    df_scores = appliquer_champion(champion, X, customer_ids, version_active)
    ecrire_scores(df_scores)

    log_event(
        logger, "INFO", "ML", "PIPELINE", "scores reappliques (skip-training)",
        {"version_active": version_active, "n_scores": len(df_scores)},
    )
    return {
        "auc_nouveau": auc_champion,
        "decision": {"promu": False, "version_active": version_active},
        "n_scores": len(df_scores),
        "avertissements": [],
    }


def _detecter_drift(X):
    # Compare les features courantes au snapshot du run precedent (PSI)
    # Compares the current features to the previous run's snapshot (PSI)
    # Sans snapshot anterieur (premier run), le drift est simplement ignore.
    # Without an earlier snapshot (first run), drift is simply skipped.
    if not FEATURES_SNAPSHOT_PATH.exists():
        log_event(logger, "INFO", "ML", "DRIFT", "pas de snapshot anterieur, drift ignore", {})
        return {"rapport": [], "drift_detecte": False}

    X_reference = pd.read_parquet(FEATURES_SNAPSHOT_PATH)
    return rapport_drift(X_reference, X)


def _sauvegarder_snapshot_features(X):
    # Persiste les features du run courant, pour la detection de drift du run suivant
    # Persists this run's features, for the next run's drift detection
    FEATURES_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    X.to_parquet(FEATURES_SNAPSHOT_PATH, index=False)


def _attacher_rapport_drift(run_id, drift):
    # Attache le rapport de drift au run MLflow, pour affichage dans le dashboard
    # Attaches the drift report to the MLflow run, for display in the dashboard
    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    with mlflow.start_run(run_id=run_id):
        mlflow.log_dict(drift, "drift_report.json")


@tracer("ML", "PIPELINE", logger)
def run_ml_pipeline(skip_training=False):
    # Enchaine les 8 etapes de la politique MLOps (voir docstring du module)
    # Chains the 8 steps of the MLOps policy (see module docstring)
    X, y, customer_ids = construire_features()

    if skip_training:
        return _reappliquer_champion_sans_entrainement(X, customer_ids)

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

    # 2. Drift
    drift = _detecter_drift(X)
    if drift["drift_detecte"]:
        avertissements.append({
            "type": "drift", "message": "Drift PSI detecte -- reentrainement force",
        })

    # 3. Entrainement (CV 5-fold stratifie)
    modele, auc_nouveau, run_id = entrainer_churn(X, y)
    _sauvegarder_snapshot_features(X)
    _attacher_rapport_drift(run_id, drift)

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
    parser = argparse.ArgumentParser(description="Pipeline MLOps churn -- dataBank CI")
    parser.add_argument(
        "--skip-training", action="store_true",
        help="Reapplique le champion actuel sans reentrainer (post-rollback)",
    )
    args = parser.parse_args()

    try:
        resultat = run_ml_pipeline(skip_training=args.skip_training)
        auc_affiche = resultat["auc_nouveau"]
        auc_texte = f"{auc_affiche:.4f}" if auc_affiche is not None else "N/A"
        print(
            f"ML OK -- AUC={auc_texte} | "
            f"version_active={resultat['decision']['version_active']} | "
            f"scores={resultat['n_scores']}"
        )
        sys.exit(EXIT_SUCCESS)
    except Exception as exc:
        log_event(logger, "ERROR", "ML", "PIPELINE", "echec du pipeline ML", {"erreur": str(exc)})
        print(f"ML PARTIAL -- echec : {exc}", file=sys.stderr)
        sys.exit(EXIT_PARTIAL)
