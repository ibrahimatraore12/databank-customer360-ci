"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Intelligence Artificielle : statut du modele de churn, importance des
features, distribution du score de risque, actions recommandees et suivi
de la performance (AUC) entre versions.
"""

import sys
from pathlib import Path

import mlflow
import pandas as pd
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from config import AUC_MIN_CHURN, MLFLOW_EXPERIMENT, MLFLOW_TRACKING_URI  # noqa: E402
from components.charts import ATTENTION, CRITIQUE, POSITIF, bar_chart, ligne_temporelle  # noqa: E402
from components.ui import (  # noqa: E402
    calculer_score_risque,
    charger_customer_360_scored,
    formatter_montant,
    libelle_feature,
    selecteur_langue,
    signature_footer,
    t,
)
from ml.registry import champion_actuel  # noqa: E402

COULEURS_SCORE_RISQUE = {"Faible": POSITIF, "Modéré": ATTENTION, "Élevé": CRITIQUE}


def _bucket_risque(score):
    if score > 70:
        return "Élevé"
    if score >= 40:
        return "Modéré"
    return "Faible"


st.set_page_config(page_title="dataBank CI -- Intelligence Artificielle", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("ml.title"))
st.caption(t("ml.subtitle"))
st.info(
    "Le modèle analyse le comportement transactionnel, l engagement digital "
    "et l historique de réclamations pour calculer un score de risque de "
    "départ (0 à 100) pour chaque client et proposer des actions concrètes."
)

mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
champion_version, auc_champion = champion_actuel()

# --- Statut du modele, format professionnel ---
# --- Model status, professional format ---
if champion_version is None:
    st.warning(t("ml.no_champion"))
    st.stop()

if auc_champion is not None and auc_champion >= AUC_MIN_CHURN:
    st.success(
        f"**Modèle opérationnel** -- Version {champion_version.version} · "
        f"Performance (AUC) : {auc_champion:.2f} · Seuil minimum requis : {AUC_MIN_CHURN:.2f}"
    )
else:
    st.warning(
        f"**Modèle sous surveillance** -- Version {champion_version.version} · "
        f"Performance (AUC) : {auc_champion:.2f} en dessous du seuil requis ({AUC_MIN_CHURN:.2f})"
    )

col1, col2 = st.columns(2)
col1.metric(t("ml.champion_version"), champion_version.version)
col2.metric(t("ml.champion_auc"), f"{auc_champion:.4f}" if auc_champion is not None else "N/A")

try:
    df = charger_customer_360_scored()
    df["_score_risque"] = calculer_score_risque(df)
    df["_bucket_risque"] = df["_score_risque"].apply(_bucket_risque)
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()

st.subheader(t("ml.history_title"))
try:
    runs = mlflow.search_runs(experiment_names=[MLFLOW_EXPERIMENT])
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()
colonnes_affichees = [
    c for c in [
        "run_id", "start_time", "metrics.auc", "metrics.accuracy",
        "metrics.n_test", "metrics.n_positive_test",
    ] if c in runs.columns
]
st.dataframe(runs[colonnes_affichees], use_container_width=True, hide_index=True)

# --- Evolution de l AUC entre versions du modele ---
# --- AUC evolution across model versions ---
if "metrics.auc" in runs.columns and len(runs) > 1:
    historique_auc = runs[["start_time", "metrics.auc"]].dropna().sort_values("start_time")
    historique_auc.columns = ["date_run", "auc"]
    fig = ligne_temporelle(
        historique_auc, "date_run", "auc",
        titre="Évolution de la performance (AUC) entre versions", annoter_dernier_point=True,
    )
    st.plotly_chart(fig, use_container_width=True)

# --- Feature importance (noms en francais) ---
# --- Feature importance (French names) ---
st.subheader(t("ml.feature_importance_title"))
try:
    importances = mlflow.artifacts.load_dict(
        f"runs:/{champion_version.run_id}/feature_importance_top10.json"
    )
    top_feature, top_valeur = next(iter(importances.items()))
    st.caption(
        f"La variable **« {libelle_feature(top_feature)} »** explique "
        f"**{top_valeur * 100:.0f} %** de la décision du modèle."
    )
    df_importance = pd.DataFrame({
        "feature": [libelle_feature(f) for f in importances.keys()],
        "importance": list(importances.values()),
    }).sort_values("importance", ascending=True)
    fig = bar_chart(df_importance, "feature", "importance", horizontal=True)
    st.plotly_chart(fig, use_container_width=True)
except Exception:
    st.info(t("common.no_data"))

# --- Distribution du score de risque (colore par bucket) ---
# --- Risk score distribution (colored by bucket) ---
st.subheader("Distribution du score de risque")
nb_eleve = int((df["_bucket_risque"] == "Élevé").sum())
nb_modere = int((df["_bucket_risque"] == "Modéré").sum())
nb_faible = int((df["_bucket_risque"] == "Faible").sum())
st.caption(f"{nb_eleve} client(s) en zone rouge (score > 70).")

distribution = (
    df["_bucket_risque"].value_counts().reindex(["Faible", "Modéré", "Élevé"], fill_value=0)
    .reset_index()
)
distribution.columns = ["bucket", "nb_clients"]
fig = bar_chart(distribution, "bucket", "nb_clients", couleurs=COULEURS_SCORE_RISQUE)
st.plotly_chart(fig, use_container_width=True)

# --- Actions proposees par l IA, 3 encadres colores ---
# --- Actions proposed by the AI, 3 colored boxes ---
st.subheader("Actions proposées par l'IA")
valeur_eleve = df.loc[df["_bucket_risque"] == "Élevé", "solde_total_xof"].sum()

st.error(
    f"**{nb_eleve} clients** -- Score > 70 (Risque Élevé)  \n"
    f"Action : Contact conseiller prioritaire sous 48h  \n"
    f"Valeur portefeuille concerné : {formatter_montant(valeur_eleve)}"
)
st.warning(
    f"**{nb_modere} clients** -- Score 40-70 (Risque Modéré)  \n"
    f"Action : Envoi offre de fidélisation personnalisée"
)
st.success(
    f"**{nb_faible} clients** -- Score < 40 (Risque Faible)  \n"
    f"Action : Proposition cross-sell -- potentiel élevé"
)

st.subheader(t("ml.drift_title"))
try:
    drift = mlflow.artifacts.load_dict(f"runs:/{champion_version.run_id}/drift_report.json")
    if drift["rapport"]:
        st.dataframe(pd.DataFrame(drift["rapport"]), use_container_width=True, hide_index=True)
    else:
        st.caption("Pas de snapshot de reference pour ce run (premier entrainement).")
except Exception:
    st.info(t("common.no_data"))

st.divider()
if st.button(t("ml.retrain_button")):
    with st.spinner(t("ml.retrain_running")):
        try:
            from pipelines.run_ml_pipeline import main as entrainer_modele_ml

            entrainer_modele_ml()
            st.success(t("ml.retrain_done"))
            st.cache_data.clear()
            st.rerun()
        except Exception:
            st.error("Le réentraînement a échoué. Veuillez contacter l administrateur.")

signature_footer()
