"""
Persist and retrieve the champion churn model via the MLflow Model Registry.

Analytics Engineer : Ibrahima TRAORE
"""

import mlflow
import mlflow.xgboost
from mlflow.tracking import MlflowClient

from config import AUC_MIN_CHURN, MLFLOW_EXPERIMENT, MLFLOW_TRACKING_URI, MODEL_REGISTRY_NAME
from ml.model import PARAMS_XGB
from src.logger import log_event, setup_logger

logger = setup_logger("registry", "ml")


def _client() -> MlflowClient:
    # Cree un client MlflowClient pointe sur notre tracking URI local
    # Creates an MlflowClient pointed at our local tracking URI
    return MlflowClient(tracking_uri=MLFLOW_TRACKING_URI)


def _champion_actuel(client: MlflowClient) -> tuple:
    # Retourne (version_info, auc) du modele en stage Production, ou (None, None)
    # Returns (version_info, auc) of the model in stage Production, or (None, None)
    try:
        versions = client.get_latest_versions(MODEL_REGISTRY_NAME, stages=["Production"])
    except Exception:
        return None, None
    if not versions:
        return None, None
    version = versions[0]
    run = client.get_run(version.run_id)
    return version, run.data.metrics.get("auc")


def save_model(model, metriques: dict) -> None:
    """
    Log the model and its metrics to MLflow, then promote it to Production
    if it beats the current champion and clears the minimum AUC bar.

    Args:
        model: The fitted classifier to persist.
        metriques: Metrics dict returned by evaluate_model() (must include
            "auc"). Note: this function pops the non-scalar "drift" key out
            of `metriques` (if present) to log it as its own JSON artifact,
            since MLflow metrics must be plain numbers.

    Returns:
        None.
    """
    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    mlflow.set_experiment(MLFLOW_EXPERIMENT)
    client = _client()

    # Champion actuel avant d'en enregistrer un nouveau, pour la comparaison
    # Current champion before registering a new one, for the comparison
    _, auc_champion = _champion_actuel(client)

    # Le drift n'est pas un scalaire : on le retire avant de loguer les
    # metriques numeriques, et on le logue a part en tant qu'artefact JSON.
    # Drift isn't a scalar: strip it out before logging the numeric
    # metrics, and log it separately as its own JSON artifact.
    drift = metriques.pop("drift", None)

    with mlflow.start_run() as run:
        mlflow.log_params(PARAMS_XGB)
        mlflow.log_metrics(metriques)
        mlflow.xgboost.log_model(model, artifact_path="model")

        if drift is not None:
            mlflow.log_dict(drift, "drift_report.json")

        importances = dict(zip(model.feature_names_in_, model.feature_importances_.tolist()))
        top10 = dict(sorted(importances.items(), key=lambda kv: kv[1], reverse=True)[:10])
        mlflow.log_dict(top10, "feature_importance_top10.json")

        run_id = run.info.run_id

    auc_nouveau = metriques["auc"]
    nouvelle_version = mlflow.register_model(f"runs:/{run_id}/model", MODEL_REGISTRY_NAME)

    doit_promouvoir = auc_nouveau >= AUC_MIN_CHURN and (
        auc_champion is None or auc_nouveau > auc_champion
    )

    if doit_promouvoir:
        client.transition_model_version_stage(
            name=MODEL_REGISTRY_NAME, version=nouvelle_version.version,
            stage="Production", archive_existing_versions=True,
        )
        log_event(
            logger, "INFO", "ML", "PROMOTION",
            f"promotion : v{nouvelle_version.version} (AUC={auc_nouveau:.4f})",
            {"version": nouvelle_version.version, "auc_champion_precedent": auc_champion},
        )
    else:
        client.transition_model_version_stage(
            name=MODEL_REGISTRY_NAME, version=nouvelle_version.version, stage="Archived",
        )
        log_event(
            logger, "WARNING", "ML", "PROMOTION",
            f"champion conserve (AUC={auc_champion}) : nouveau modele (AUC={auc_nouveau:.4f}) non promu",
            {"version_rejetee": nouvelle_version.version},
        )


def champion_actuel() -> tuple:
    """
    Return the current Production champion's version info and AUC.

    Returns:
        A (version_info, auc) tuple, or (None, None) if no champion exists yet.
    """
    return _champion_actuel(_client())


def load_model():
    """
    Load the current Production champion from the MLflow Model Registry.

    Returns:
        The native XGBoost classifier currently in stage Production.
    """
    # Charge le modele XGBoost natif actuellement en stage Production
    # Loads the native XGBoost model currently in stage Production
    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    return mlflow.xgboost.load_model(f"models:/{MODEL_REGISTRY_NAME}/Production")


def version_production() -> str:
    """
    Return the registry version number currently in stage Production.

    Returns:
        The version number as a string, or "N/A" if no champion exists yet.
    """
    # Utilise pour tracer la version a l'origine des scores dans ml_scores
    # Used to trace which version produced the scores in ml_scores
    version, _ = _champion_actuel(_client())
    return version.version if version else "N/A"


def rollback(version: str) -> None:
    """
    Manually put an earlier model version back into Production (rollback).

    Args:
        version: Registry version number to restore.

    Returns:
        None.
    """
    client = _client()
    client.transition_model_version_stage(
        name=MODEL_REGISTRY_NAME, version=version, stage="Production", archive_existing_versions=True,
    )
    log_event(
        logger, "WARNING", "ML", "ROLLBACK", f"rollback vers la version {version}", {"version": version},
    )
