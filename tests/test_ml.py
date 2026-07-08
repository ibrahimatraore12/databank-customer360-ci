"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Tests unitaires ml/features.py et ml/drift.py -- sur des donnees
synthetiques (pas de dependance a DuckDB ni au dataset reel).
"""

import pandas as pd

from config import DRIFT_PSI_SEUIL
from ml.drift import calculer_psi
from ml.features import construire_features


def _customer_360_synthetique():
    return pd.DataFrame({
        "customer_id": ["C1", "C2", "C3", "C4"],
        "churn_flag": [True, False, False, True],
        "recence_jours": [90, 10, 5, 120],
        "derniere_txn_datetime": pd.to_datetime(["2025-01-01"] * 4),
        "date_snapshot": pd.to_datetime(["2025-06-01"] * 4),
        "segment": ["Mass", "Premier", "Mass", "Youth"],
        "monthly_income_xof": [100000, 200000, 150000, 90000],
        "mobile_app_active": [True, False, True, False],
    })


def test_construire_features_exclut_les_colonnes_de_fuite():
    X, y, ids = construire_features(_customer_360_synthetique())

    for colonne in ("customer_id", "churn_flag", "recence_jours", "derniere_txn_datetime", "date_snapshot"):
        assert colonne not in X.columns

    assert list(y) == [1, 0, 0, 1]
    assert list(ids) == ["C1", "C2", "C3", "C4"]
    assert "mobile_app_active" in X.columns
    assert X["mobile_app_active"].dtype != bool  # cast en 0/1


def test_construire_features_encode_les_categorielles():
    X, _, _ = construire_features(_customer_360_synthetique())
    colonnes_segment = [c for c in X.columns if c.startswith("segment_")]
    assert colonnes_segment  # one-hot genere au moins une colonne segment_*
    assert "segment" not in X.columns


def test_calculer_psi_distributions_identiques():
    serie = pd.Series(range(100))
    assert calculer_psi(serie, serie) < 0.01


def test_calculer_psi_distributions_tres_differentes():
    reference = pd.Series(range(100))
    actuelle = pd.Series(range(500, 600))
    assert calculer_psi(reference, actuelle) > DRIFT_PSI_SEUIL
