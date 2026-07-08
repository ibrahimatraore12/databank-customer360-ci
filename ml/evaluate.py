"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Evaluation et versioning : compare le nouveau modele au champion en
Production, promeut ou conserve, applique le champion aux clients et
ecrit les scores dans la table DuckDB ml_scores.
"""

import duckdb
import mlflow
import pandas as pd
from mlflow.tracking import MlflowClient

from config import AUC_MIN_CHURN, DUCKDB_PATH, MLFLOW_TRACKING_URI, MODEL_REGISTRY_NAME
from src.logger import log_event, setup_logger

logger = setup_logger("evaluate", "ml")


def _client():
    # Cree un client MlflowClient pointe sur notre tracking URI local
    # Creates an MlflowClient pointed at our local tracking URI
    return MlflowClient(tracking_uri=MLFLOW_TRACKING_URI)


def obtenir_champion_actuel(client=None):
    # Retourne (version_info, auc) du modele en stage Production, ou (None, None)
    # Returns (version_info, auc) of the model in stage Production, or (None, None)
    client = client or _client()
    try:
        versions = client.get_latest_versions(MODEL_REGISTRY_NAME, stages=["Production"])
    except Exception:
        return None, None
    if not versions:
        return None, None
    version = versions[0]
    run = client.get_run(version.run_id)
    auc = run.data.metrics.get("auc_cv_mean")
    return version, auc


def enregistrer_et_comparer(run_id, auc_nouveau):
    # Enregistre le modele du run dans le Model Registry et decide de la promotion
    # Registers the run's model in the Model Registry and decides on promotion
    # AUC nouveau > AUC champion ET >= AUC_MIN_CHURN -> promotion, ancien archive
    # sinon -> champion conserve, nouvelle version archivee, decision loguee
    # new AUC > champion AUC AND >= AUC_MIN_CHURN -> promote, archive the old one
    # otherwise -> keep champion, archive the new version, log the decision
    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    client = _client()
    model_uri = f"runs:/{run_id}/model"

    champion_version, auc_champion = obtenir_champion_actuel(client)
    nouvelle_version = mlflow.register_model(model_uri, MODEL_REGISTRY_NAME)

    doit_promouvoir = auc_nouveau >= AUC_MIN_CHURN and (
        auc_champion is None or auc_nouveau > auc_champion
    )

    if doit_promouvoir:
        client.transition_model_version_stage(
            name=MODEL_REGISTRY_NAME,
            version=nouvelle_version.version,
            stage="Production",
            archive_existing_versions=True,
        )
        message = (
            f"Promotion : v{nouvelle_version.version} (AUC={auc_nouveau:.4f}) "
            f"remplace le champion (AUC={auc_champion})"
        )
        log_event(logger, "INFO", "ML", "PROMOTION", message, {"version": nouvelle_version.version})
        version_active = nouvelle_version.version
    else:
        client.transition_model_version_stage(
            name=MODEL_REGISTRY_NAME, version=nouvelle_version.version, stage="Archived",
        )
        message = (
            f"Champion conserve (AUC={auc_champion}) : nouveau modele "
            f"(AUC={auc_nouveau:.4f}) non promu (seuil={AUC_MIN_CHURN})"
        )
        log_event(
            logger, "WARNING", "ML", "PROMOTION", message, {"version_rejetee": nouvelle_version.version},
        )
        version_active = champion_version.version if champion_version else nouvelle_version.version

    return {"promu": doit_promouvoir, "version_active": version_active, "message": message}


def rollback(version, client=None):
    # Remet une version anterieure du modele en Production (rollback manuel)
    # Puts an earlier model version back into Production (manual rollback)
    client = client or _client()
    client.transition_model_version_stage(
        name=MODEL_REGISTRY_NAME, version=version, stage="Production", archive_existing_versions=True,
    )
    log_event(
        logger, "WARNING", "ML", "ROLLBACK", f"rollback vers la version {version}", {"version": version},
    )


def charger_champion():
    # Charge le modele XGBoost natif actuellement en stage Production
    # Loads the native XGBoost model currently in stage Production
    import mlflow.xgboost
    return mlflow.xgboost.load_model(f"models:/{MODEL_REGISTRY_NAME}/Production")


def appliquer_champion(modele, X, customer_ids, version_modele):
    # Score les clients avec le champion et retourne un DataFrame de scores
    # Scores the customers with the champion and returns a scores DataFrame
    scores = modele.predict_proba(X)[:, 1]
    return pd.DataFrame({
        "customer_id": customer_ids.values,
        "score_churn": scores,
        "version_modele": str(version_modele),
        "date_scoring": pd.Timestamp.now().isoformat(timespec="seconds"),
    })


def ecrire_scores(df_scores, chemin_duckdb=None):
    # Ecrit/remplace la table ml_scores dans DuckDB (schema main_ml)
    # Writes/replaces the ml_scores table in DuckDB (main_ml schema)
    chemin_duckdb = chemin_duckdb or DUCKDB_PATH
    con = duckdb.connect(str(chemin_duckdb))
    try:
        con.execute("create schema if not exists main_ml")
        con.register("df_scores", df_scores)
        con.execute("create or replace table main_ml.ml_scores as select * from df_scores")
    finally:
        con.close()
    log_event(
        logger, "INFO", "ML", "SCORING", "scores ecrits dans ml_scores",
        {"n_clients": len(df_scores)},
    )
    return df_scores
