"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Detection de drift : Population Stability Index (PSI) entre la distribution
de features utilisee au dernier entrainement et celle du run courant.
"""

import numpy as np
import pandas as pd

from config import DRIFT_PSI_SEUIL
from src.logger import log_event, setup_logger

logger = setup_logger("drift", "ml")


def calculer_psi(distribution_reference, distribution_actuelle, n_bins=10):
    # Calcule le PSI entre deux distributions numeriques
    # Computes the PSI between two numeric distributions
    # PSI < 0.1 : stable | 0.1-0.2 : a surveiller | > 0.2 : drift significatif
    # PSI < 0.1: stable | 0.1-0.2: watch | > 0.2: significant drift
    reference = pd.Series(distribution_reference).dropna().astype(float)
    actuelle = pd.Series(distribution_actuelle).dropna().astype(float)

    if reference.empty or actuelle.empty:
        return 0.0

    bornes = np.unique(np.quantile(reference, np.linspace(0, 1, n_bins + 1)))
    if len(bornes) < 2:
        return 0.0
    bornes[0], bornes[-1] = -np.inf, np.inf

    freq_ref, _ = np.histogram(reference, bins=bornes)
    freq_act, _ = np.histogram(actuelle, bins=bornes)

    prop_ref = np.clip(freq_ref / max(len(reference), 1), 1e-4, None)
    prop_act = np.clip(freq_act / max(len(actuelle), 1), 1e-4, None)

    return float(np.sum((prop_act - prop_ref) * np.log(prop_act / prop_ref)))


def rapport_drift(features_reference, features_actuelles, colonnes=None):
    # Calcule le PSI colonne par colonne (numeriques, communes aux deux jeux)
    # Computes the PSI column by column (numeric, common to both feature sets)
    # Retourne {"rapport": [...], "drift_detecte": bool}
    # Returns {"rapport": [...], "drift_detecte": bool}
    colonnes = colonnes or [
        c for c in features_actuelles.columns
        if c in features_reference.columns
        and pd.api.types.is_numeric_dtype(features_actuelles[c])
    ]

    rapport = []
    for colonne in colonnes:
        psi = calculer_psi(features_reference[colonne], features_actuelles[colonne])
        rapport.append({
            "colonne": colonne,
            "psi": round(psi, 4),
            "drift": psi > DRIFT_PSI_SEUIL,
        })
    rapport.sort(key=lambda r: r["psi"], reverse=True)

    drift_detecte = any(r["drift"] for r in rapport)
    if drift_detecte:
        colonnes_drift = [r["colonne"] for r in rapport if r["drift"]]
        log_event(
            logger, "WARNING", "ML", "DRIFT", "drift detecte -- reentrainement force",
            {"colonnes": colonnes_drift, "seuil": DRIFT_PSI_SEUIL},
        )
    else:
        log_event(logger, "INFO", "ML", "DRIFT", "aucun drift significatif", {"seuil": DRIFT_PSI_SEUIL})

    return {"rapport": rapport, "drift_detecte": drift_detecte}
