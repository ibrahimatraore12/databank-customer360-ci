"""
Train and evaluate the churn prediction model.

Analytics Engineer : Ibrahima TRAORE
"""

import pandas as pd
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
from xgboost import XGBClassifier

from config import FEATURES_SNAPSHOT_PATH
from ml.drift import rapport_drift

# max_depth faible + regularisation : le pipeline de production entraine sur
# customer_360 complet (540 obs, dont 400 synthetiques -- voir Etape 0/2 et
# ml/data.py::load_data), mais une partie du signal y est injectee par
# construction (voir docs/model_comparison.md) -- on reste prudent sur la
# complexite du modele plutot que de sur-ajuster ce signal partiellement
# artificiel.
# Low max_depth + regularization: the production pipeline trains on the
# full customer_360 (540 obs, 400 of them synthetic -- see Step 0/2 and
# ml/data.py::load_data), but part of that signal is injected by
# construction (see docs/model_comparison.md) -- we stay conservative on
# model complexity rather than overfitting a partially artificial signal.
PARAMS_XGB = dict(
    n_estimators=150,
    max_depth=2,
    learning_rate=0.05,
    subsample=0.8,
    colsample_bytree=0.7,
    reg_lambda=2.0,
    min_child_weight=2,
    eval_metric="auc",
    random_state=42,
    n_jobs=1,  # determinisme complet (le calcul multi-thread de 'hist' n'est pas reproductible bit-a-bit)
)


def train_model(X_train: pd.DataFrame, y_train: pd.Series) -> XGBClassifier:
    """
    Train an XGBoost classifier on the training set.

    Args:
        X_train: Preprocessed training features (numeric, one-hot encoded).
        y_train: Training target (0/1).

    Returns:
        The fitted XGBoost classifier.
    """
    # Entraine un XGBoost regularise, adapte a un petit volume d'observations
    # Trains a regularized XGBoost, suited to a small number of observations
    modele = XGBClassifier(**PARAMS_XGB)
    modele.fit(X_train, y_train)
    return modele


def evaluate_model(model: XGBClassifier, X_test: pd.DataFrame, y_test: pd.Series) -> dict:
    """
    Evaluate a trained model on the held-out test set.

    Args:
        model: A fitted classifier exposing predict_proba.
        X_test: Preprocessed test features (numeric, one-hot encoded).
        y_test: Test target (0/1).

    Returns:
        A dict of metrics: auc, accuracy, precision, recall, n_test,
        n_positive_test, plus a non-scalar "drift" key (PSI report vs the
        previous run's test-set snapshot) that save_model() strips out
        before logging the rest to MLflow as plain numeric metrics.
    """
    # Calcule les probabilites puis les metriques standard sur le jeu de test
    # Computes probabilities then standard metrics on the test set
    proba = model.predict_proba(X_test)[:, 1]
    predictions = (proba >= 0.5).astype(int)

    metriques = {
        "auc": float(roc_auc_score(y_test, proba)),
        "accuracy": float(accuracy_score(y_test, predictions)),
        "precision": float(precision_score(y_test, predictions, zero_division=0)),
        "recall": float(recall_score(y_test, predictions, zero_division=0)),
        "n_test": int(len(y_test)),
        "n_positive_test": int(y_test.sum()),
    }

    # Drift PSI entre le jeu de test courant et le snapshot du run precedent
    # (sans reference anterieure, le drift est simplement ignore).
    # Drift PSI between the current test set and the previous run's
    # snapshot (with no earlier reference, drift is simply skipped).
    if FEATURES_SNAPSHOT_PATH.exists():
        X_reference = pd.read_parquet(FEATURES_SNAPSHOT_PATH)
        metriques["drift"] = rapport_drift(X_reference, X_test)
    else:
        metriques["drift"] = {"rapport": [], "drift_detecte": False}

    FEATURES_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    X_test.to_parquet(FEATURES_SNAPSHOT_PATH, index=False)

    return metriques
