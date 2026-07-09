"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Orchestration MLOps : charge le mart Gold customer_360, entraine et evalue
le modele de churn sur un split train/test, le sauvegarde (MLflow Registry,
promotion automatique si meilleur que le champion actuel -- voir
ml/registry.py::save_model), puis score l'ensemble des clients pour le
dashboard.

Code retour : 0 = SUCCESS, 2 = PARTIAL (echec ML, non bloquant pour le dashboard).
"""

import sys

import duckdb
import pandas as pd

from config import DUCKDB_PATH, EXIT_PARTIAL, EXIT_SUCCESS
from ml.data import get_X_y, load_data, preprocess_data, split_data
from ml.model import evaluate_model, train_model
from ml.registry import save_model, version_production
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("run_ml_pipeline", "ml")


def _ecrire_scores_population(model, X: pd.DataFrame, df: pd.DataFrame) -> int:
    # Score tous les clients (pas seulement le jeu de test) pour le dashboard
    # Scores every customer (not just the test set), for the dashboard
    X_prep = preprocess_data(X, fit=False)
    scores = model.predict_proba(X_prep)[:, 1]

    df_scores = pd.DataFrame({
        "customer_id": df["customer_id"].values,
        "score_churn": scores,
        "version_modele": version_production(),
        "date_scoring": pd.Timestamp.now().isoformat(timespec="seconds"),
    })

    con = duckdb.connect(str(DUCKDB_PATH))
    try:
        con.execute("create schema if not exists main_ml")
        con.register("df_scores", df_scores)
        con.execute("create or replace table main_ml.ml_scores as select * from df_scores")
    finally:
        con.close()

    return len(df_scores)


@tracer("ML", "PIPELINE", logger)
def main() -> dict:
    """
    Run the full churn training pipeline: load, split, preprocess, train,
    evaluate, persist and score.

    Returns:
        The metrics dict returned by evaluate_model(), with an extra
        "n_scores" key for the number of customers scored.
    """
    # Charge le mart Gold, prepare les features et separe train/test
    # Loads the Gold mart, prepares the features and splits train/test
    df = load_data(str(DUCKDB_PATH), table="main_marts.customer_360")
    X, y = get_X_y(df, target_column="churn_flag")
    X_train, X_test, y_train, y_test = split_data(X, y)

    X_train_prep = preprocess_data(X_train, fit=True)
    X_test_prep = preprocess_data(X_test, fit=False)

    # Entraine, evalue et persiste (MLflow Registry + promotion eventuelle)
    # Trains, evaluates and persists (MLflow Registry + eventual promotion)
    model = train_model(X_train_prep, y_train)
    metriques = evaluate_model(model, X_test_prep, y_test)
    save_model(model, metriques)

    # Applique le champion actif a tous les clients pour le dashboard
    # Applies the active champion to every customer, for the dashboard
    n_scores = _ecrire_scores_population(model, X, df)
    metriques["n_scores"] = n_scores

    log_event(logger, "INFO", "ML", "PIPELINE", "pipeline ML termine", metriques)
    return metriques


if __name__ == "__main__":
    try:
        resultat = main()
        print(
            f"ML OK -- AUC={resultat['auc']:.4f} (test n={resultat['n_test']}) | "
            f"scores={resultat['n_scores']}"
        )
        sys.exit(EXIT_SUCCESS)
    except Exception as exc:
        log_event(logger, "ERROR", "ML", "PIPELINE", "echec du pipeline ML", {"erreur": str(exc)})
        print(f"ML PARTIAL -- echec : {exc}", file=sys.stderr)
        sys.exit(EXIT_PARTIAL)
