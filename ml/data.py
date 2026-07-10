"""
Load, split and preprocess churn data from the DuckDB Gold layer.

Analytics Engineer : Ibrahima TRAORE
"""

import duckdb
import pandas as pd
from sklearn.model_selection import train_test_split

from src.logger import log_event, setup_logger

logger = setup_logger("ml_data", "ml")

# Colonnes exclues des features : identifiants, dates brutes, colonnes trop
# granulaires pour 140 observations, et toute colonne qui definit le label
# (recence_jours/derniere_txn_datetime sont la definition meme de churn_flag,
# les inclure serait une fuite de donnees).
# Columns excluded from the features: ids, raw dates, columns too granular
# for 140 observations, and any column that defines the label
# (recence_jours/derniere_txn_datetime literally define churn_flag,
# including them would be a data leak).
#
# CONCEPT : Data Leakage
# recence_jours > 60 est UN DES 4 criteres qui DEFINISSENT churn_flag
# (voir customer_360.sql, Etape 1). L'inclure comme feature reviendrait a
# donner au modele une partie de la reponse -- il apprendrait "quand
# recence_jours > 60, prediction = churn" avec un AUC proche de 1.0 en
# test, mais totalement inutile en production ou recence_jours n'est
# connu qu'APRES coup. Analogie bancaire : c'est comme noter un dossier
# de credit en utilisant "a fait defaut" comme variable explicative du
# defaut -- le modele "predit" parfaitement un evenement qu'on lui a deja
# donne la reponse.
#
# is_synthetic est exclu pour la meme famille de raison, mais un biais
# METHODOLOGIQUE plutot qu'une fuite de label : si le modele apprend a
# distinguer un client synthetique d'un client reel (les distributions ne
# sont jamais parfaitement identiques, voir Etape 0), il pourrait se
# servir de ce signal comme proxy du churn PARCE QUE le taux de churn
# differe entre les deux populations (15.7% reel vs 10.8% synthetique) --
# un raccourci qui n'existe pas en production (un nouveau client n'a pas
# de flag is_synthetic).
COLONNES_EXCLUES = {
    "customer_id", "full_name", "date_of_birth", "onboarding_date",
    "last_contact_date", "derniere_txn_datetime", "date_snapshot",
    "recence_jours", "primary_branch_id", "branch_name", "city", "district",
    "is_synthetic",
}

COLONNES_CATEGORIELLES = [
    "gender", "segment", "occupation", "kyc_level", "risk_band",
    "marital_status", "preferred_channel", "branch_type", "tendance_3m",
    "mobile_money_provider",
]

# Memorise les colonnes one-hot apprises lors du dernier preprocess_data(fit=True),
# pour aligner le jeu de test (ou toute inference future) dessus.
# Remembers the one-hot columns learned during the last preprocess_data(fit=True),
# to align the test set (or any future inference) onto them.
_ETAT_PREPROCESSING = {"colonnes_train": None}


def load_data(
    duckdb_path: str, table: str = "main_marts.ml_features", use_synthetic: bool = True
) -> pd.DataFrame:
    """
    Load ML features from the DuckDB Gold layer.
    Charge les features ML depuis la couche Gold DuckDB.

    # CONCEPT : Gold Layer
    # Dans l'architecture Medaillon, la couche Gold contient les donnees
    # pretes pour la consommation analytique et ML. ml_features est une
    # vue DEDIEE avec uniquement les colonnes pertinentes pour le modele
    # (pas toutes les colonnes de customer_360, qui contient aussi
    # full_name, last_contact_date... sans valeur predictive).
    #
    # PARAMETRE use_synthetic :
    # True  -> Dataset complet (140 reels + 400 synthetiques) = n=540
    #          -> Utiliser pour entrainer XGBoost / Random Forest (Scenario B)
    # False -> Dataset reel uniquement (140 clients)
    #          -> Utiliser pour la Regression Logistique baseline (Scenario A)
    #          -> Utiliser pour toute metrique communiquee comme "mesuree en production"
    #
    # LOG OBLIGATOIRE : la traçabilite du dataset utilise est une exigence
    # reglementaire bancaire (un modele de credit/churn doit pouvoir
    # justifier a un auditeur EXACTEMENT quelles donnees ont servi a
    # l'entrainer).

    Args:
        duckdb_path: Path to the DuckDB database file.
        table: Fully qualified table name (default: "main_marts.ml_features").
        use_synthetic: If True, includes the 400 synthetic customers
            (n=540). If False, real customers only (n=140).

    Returns:
        The table contents as a DataFrame (is_synthetic still present --
        stripped later by get_X_y, kept here for callers who need to
        report the split before feature extraction).
    """
    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        df = con.execute(f"select * from {table}").df()
    finally:
        con.close()

    if not use_synthetic:
        df = df.loc[~df["is_synthetic"]].reset_index(drop=True)

    log_event(
        logger, "INFO", "ML", "LOAD_DATA",
        "dataset charge",
        {"table": table, "use_synthetic": use_synthetic, "n_lignes": len(df),
         "n_churn": int(df["churn_flag"].sum()) if "churn_flag" in df.columns else None},
    )
    return df


def get_X_y(df: pd.DataFrame, target_column: str = "churn_flag") -> tuple[pd.DataFrame, pd.Series]:
    """
    Split a DataFrame into a feature matrix and a target vector.
    Separe les features de la variable cible.

    # CONCEPT : Variable cible (target)
    # churn_flag : 0 = client qui reste, 1 = client qui part. Voir
    # customer_360.sql (Etape 1) pour la definition exacte a 4 criteres.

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
