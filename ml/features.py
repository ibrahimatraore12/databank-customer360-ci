"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Feature store ML : construit la matrice de features a partir du mart Gold
customer_360, pour l'entrainement et le scoring du modele de churn.
"""

import duckdb
import pandas as pd

from config import DUCKDB_PATH
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("features", "ml")

TARGET_COLUMN = "churn_flag"

# Colonnes exclues des features : identifiants, dates brutes, colonnes trop
# granulaires pour 140 observations, et toute colonne qui definit le label
# (recence_jours/derniere_txn_datetime sont la definition meme de churn_flag,
# les inclure serait une fuite de donnees).
# Columns excluded from the features: ids, raw dates, columns too granular
# for 140 observations, and any column that defines the label
# (recence_jours/derniere_txn_datetime literally define churn_flag,
# including them would be a data leak).
COLONNES_EXCLUES = {
    "customer_id", "full_name", "date_of_birth", "onboarding_date",
    "last_contact_date", "derniere_txn_datetime", "date_snapshot",
    "recence_jours", TARGET_COLUMN,
    "primary_branch_id", "branch_name", "city", "district",
}

COLONNES_CATEGORIELLES = [
    "gender", "segment", "occupation", "kyc_level", "risk_band",
    "marital_status", "preferred_channel", "branch_type",
]


def charger_customer_360(chemin_duckdb=None):
    # Lit le mart Gold customer_360 depuis DuckDB
    # Reads the Gold mart customer_360 from DuckDB
    chemin_duckdb = chemin_duckdb or DUCKDB_PATH
    con = duckdb.connect(str(chemin_duckdb), read_only=True)
    try:
        return con.execute("select * from main_marts.customer_360").df()
    finally:
        con.close()


@tracer("ML", "FEATURES", logger)
def construire_features(df=None):
    # Construit la matrice de features ML a partir de customer_360
    # Builds the ML feature matrix from customer_360
    # Retourne (X, y, customer_ids) : X encodee (numerique + one-hot),
    # y = churn_flag (0/1), customer_ids alignes sur X.
    # Returns (X, y, customer_ids): X encoded (numeric + one-hot),
    # y = churn_flag (0/1), customer_ids aligned with X.
    df = df if df is not None else charger_customer_360()

    y = df[TARGET_COLUMN].astype(int)
    customer_ids = df["customer_id"]

    colonnes_features = [c for c in df.columns if c not in COLONNES_EXCLUES]
    X = df[colonnes_features].copy()

    for col in X.select_dtypes(include="bool").columns:
        X[col] = X[col].astype(int)

    categorielles_presentes = [c for c in COLONNES_CATEGORIELLES if c in X.columns]
    X = pd.get_dummies(X, columns=categorielles_presentes, drop_first=True, dtype=int)
    X = X.fillna(0)

    log_event(
        logger, "INFO", "ML", "FEATURES", "features construites",
        {
            "n_lignes": len(X),
            "n_colonnes": int(X.shape[1]),
            "taux_churn": round(float(y.mean()), 3),
        },
    )
    return X, y, customer_ids


if __name__ == "__main__":
    X, y, ids = construire_features()
    print(f"X: {X.shape} | taux de churn: {y.mean():.1%}")
