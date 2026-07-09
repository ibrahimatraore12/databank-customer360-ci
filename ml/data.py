"""
Load, split and preprocess churn data from the DuckDB Gold layer.

Analytics Engineer : Ibrahima TRAORE
"""

import duckdb
import pandas as pd
from sklearn.model_selection import train_test_split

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
    "recence_jours", "primary_branch_id", "branch_name", "city", "district",
}

COLONNES_CATEGORIELLES = [
    "gender", "segment", "occupation", "kyc_level", "risk_band",
    "marital_status", "preferred_channel", "branch_type",
]

# Memorise les colonnes one-hot apprises lors du dernier preprocess_data(fit=True),
# pour aligner le jeu de test (ou toute inference future) dessus.
# Remembers the one-hot columns learned during the last preprocess_data(fit=True),
# to align the test set (or any future inference) onto them.
_ETAT_PREPROCESSING = {"colonnes_train": None}


def load_data(duckdb_path: str, table: str) -> pd.DataFrame:
    """
    Load a table from the DuckDB warehouse into a DataFrame.

    Args:
        duckdb_path: Path to the DuckDB database file.
        table: Fully qualified table name (e.g. "main_marts.customer_360").

    Returns:
        The full contents of the table as a pandas DataFrame.
    """
    # Ouvre une connexion DuckDB en lecture seule et charge la table entiere
    # Opens a read-only DuckDB connection and loads the whole table
    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        return con.execute(f"select * from {table}").df()
    finally:
        con.close()


def get_X_y(df: pd.DataFrame, target_column: str) -> tuple[pd.DataFrame, pd.Series]:
    """
    Split a DataFrame into a feature matrix and a target vector.

    Args:
        df: Source DataFrame (one row per customer).
        target_column: Name of the column to use as the prediction target.

    Returns:
        A (X, y) tuple: X excludes identifiers, raw dates and any column
        that would leak the target's own definition; y is the target
        column cast to int (0/1).
    """
    # Exclut les identifiants, dates brutes et colonnes qui definissent le label
    # Excludes identifiers, raw dates and columns that define the label
    colonnes_exclues = COLONNES_EXCLUES | {target_column}
    colonnes_features = [c for c in df.columns if c not in colonnes_exclues]

    X = df[colonnes_features].copy()
    y = df[target_column].astype(int)
    return X, y


def split_data(
    X: pd.DataFrame,
    y: pd.Series,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Split features and target into training and test sets.

    Args:
        X: Feature matrix.
        y: Target vector.
        test_size: Fraction of observations reserved for testing.
        random_state: Seed for reproducibility.

    Returns:
        A (X_train, X_test, y_train, y_test) tuple.
    """
    # Stratifie sur y : avec seulement 5 clients en churn sur 140, un split
    # non stratifie risquerait de vider une des deux classes du jeu de test.
    # Stratified on y: with only 5 churned customers out of 140, an
    # unstratified split risks emptying one class from the test set.
    return train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y,
    )


def preprocess_data(X: pd.DataFrame, fit: bool = True) -> pd.DataFrame:
    """
    Cast boolean columns to int and one-hot encode categorical columns.

    Args:
        X: Feature matrix to preprocess.
        fit: If True, learns the one-hot column layout from X (call this on
            the training set). If False, reuses the layout learned during
            the last fit=True call and aligns X onto it (call this on the
            test set), so train and test always end up with identical columns.

    Returns:
        A numeric DataFrame ready to feed to an XGBoost model.
    """
    X = X.copy()

    # Booleens -> 0/1
    # Booleans -> 0/1
    for colonne in X.select_dtypes(include="bool").columns:
        X[colonne] = X[colonne].astype(int)

    categorielles_presentes = [c for c in COLONNES_CATEGORIELLES if c in X.columns]
    X = pd.get_dummies(X, columns=categorielles_presentes, drop_first=True, dtype=int)
    X = X.fillna(0)

    if fit:
        _ETAT_PREPROCESSING["colonnes_train"] = list(X.columns)
        return X

    # Aligne sur les colonnes vues au fit (ajoute les manquantes a 0, retire
    # les inconnues) -- evite un mismatch de shape au moment de l'inference.
    # Aligns onto the columns seen at fit time (adds missing ones as 0, drops
    # unknown ones) -- avoids a shape mismatch at inference time.
    colonnes_train = _ETAT_PREPROCESSING["colonnes_train"]
    if colonnes_train is None:
        raise ValueError("preprocess_data(fit=False) appele avant tout preprocess_data(fit=True)")
    return X.reindex(columns=colonnes_train, fill_value=0)
