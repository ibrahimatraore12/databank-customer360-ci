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
    injecter_css_global,
    label,
    libelle,
    libelle_feature,
    logo_sidebar,
    nettoyer_colonnes,
    selecteur_langue,
    signature_footer,
    t,
    titre_page,
)
from ml.registry import champion_actuel  # noqa: E402

COULEURS_SCORE_RISQUE = {libelle("Low"): POSITIF, libelle("Medium"): ATTENTION, libelle("High"): CRITIQUE}


def _bucket_risque(score):
    # Cle interne independante de la langue -- traduite seulement a
    # l'affichage via libelle().
    # Language-independent internal key -- translated only at display
    # time via libelle().
    if score > 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


st.set_page_config(page_title="dataBank CI -- Intelligence Artificielle", page_icon="🏦", layout="wide")
injecter_css_global()
logo_sidebar()
selecteur_langue()

titre_page(t("ml.title"), t("ml.subtitle"))
st.info(t("ml.intro"))

mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
champion_version, auc_champion = champion_actuel()

# --- Statut du modele, format professionnel ---
# --- Model status, professional format ---
if champion_version is None:
    st.warning(t("ml.no_champion"))
    st.stop()

if auc_champion is not None and auc_champion >= AUC_MIN_CHURN:
    st.success(t(
        "ml.status_operational", version=champion_version.version,
        auc=f"{auc_champion:.2f}", seuil=f"{AUC_MIN_CHURN:.2f}",
    ))
else:
    st.warning(t(
        "ml.status_monitoring", version=champion_version.version,
        auc=f"{auc_champion:.2f}", seuil=f"{AUC_MIN_CHURN:.2f}",
    ))

col1, col2 = st.columns(2)
col1.metric(t("ml.champion_version"), champion_version.version)
col2.metric(t("ml.champion_auc"), f"{auc_champion:.4f}" if auc_champion is not None else "N/A")

try:
    df = charger_customer_360_scored()
    df["_score_risque"] = calculer_score_risque(df)
    df["_bucket_risque"] = df["_score_risque"].apply(_bucket_risque)
except Exception:
    st.error(t("common.data_error"))
    st.stop()

st.subheader(t("ml.history_title"))
try:
    runs = mlflow.search_runs(experiment_names=[MLFLOW_EXPERIMENT])
except Exception:
    st.error(t("common.data_error"))
    st.stop()
colonnes_affichees = [
    c for c in [
        "run_id", "start_time", "metrics.auc", "metrics.accuracy",
        "metrics.n_test", "metrics.n_positive_test",
    ] if c in runs.columns
]
st.dataframe(nettoyer_colonnes(runs[colonnes_affichees]), use_container_width=True, hide_index=True)

st.divider()

# --- Evolution de l AUC entre versions du modele ---
# --- AUC evolution across model versions ---
if "metrics.auc" in runs.columns and len(runs) > 1:
    historique_auc = runs[["start_time", "metrics.auc"]].dropna().sort_values("start_time")
    historique_auc.columns = ["date_run", "auc"]
    historique_auc_aff = nettoyer_colonnes(historique_auc)
    fig = ligne_temporelle(
        historique_auc_aff, label("date_run"), label("auc"),
        titre=t("ml.chart_auc_evolution"), annoter_dernier_point=True,
    )
    st.plotly_chart(fig, use_container_width=True)

st.divider()

# --- Feature importance (noms en francais) ---
# --- Feature importance (French names) ---
st.subheader(t("ml.feature_importance_title"))
try:
    importances = mlflow.artifacts.load_dict(
        f"runs:/{champion_version.run_id}/feature_importance_top10.json"
    )
    top_feature, top_valeur = next(iter(importances.items()))
    st.caption(t("ml.feature_caption", feature=libelle_feature(top_feature), pct=f"{top_valeur * 100:.0f}"))
    df_importance = pd.DataFrame({
        "feature": [libelle_feature(f) for f in importances.keys()],
        "importance": list(importances.values()),
    }).sort_values("importance", ascending=True)
    df_importance_aff = nettoyer_colonnes(df_importance)
    fig = bar_chart(df_importance_aff, label("feature"), label("importance"), horizontal=True)
    st.plotly_chart(fig, use_container_width=True)
except Exception:
    st.info(t("common.no_data"))

st.divider()

# --- Distribution du score de risque (colore par bucket) ---
# --- Risk score distribution (colored by bucket) ---
st.subheader(t("ml.chart_risk_distribution_title"))
nb_eleve = int((df["_bucket_risque"] == "High").sum())
nb_modere = int((df["_bucket_risque"] == "Medium").sum())
nb_faible = int((df["_bucket_risque"] == "Low").sum())
st.caption(t("ml.caption_red_zone", nb=nb_eleve))

distribution = (
    df["_bucket_risque"].value_counts().reindex(["Low", "Medium", "High"], fill_value=0)
    .reset_index()
)
distribution.columns = ["bucket", "nb_clients"]
distribution["bucket"] = distribution["bucket"].map(libelle)
distribution_aff = nettoyer_colonnes(distribution)
fig = bar_chart(distribution_aff, label("bucket"), label("nb_clients"), couleurs=COULEURS_SCORE_RISQUE)
st.plotly_chart(fig, use_container_width=True)

st.divider()

# --- Actions proposees par l IA, 3 encadres colores ---
# --- Actions proposed by the AI, 3 colored boxes ---
st.subheader(t("ml.actions_title"))
valeur_eleve = df.loc[df["_bucket_risque"] == "High", "solde_total_xof"].sum()

st.error(t("ml.action_high", nb=nb_eleve, valeur=formatter_montant(valeur_eleve)))
st.warning(t("ml.action_medium", nb=nb_modere))
st.success(t("ml.action_low", nb=nb_faible))

st.subheader(t("ml.drift_title"))
try:
    drift = mlflow.artifacts.load_dict(f"runs:/{champion_version.run_id}/drift_report.json")
    if drift["rapport"]:
        df_drift = pd.DataFrame(drift["rapport"])
        df_drift["colonne"] = df_drift["colonne"].apply(libelle_feature)
        st.dataframe(nettoyer_colonnes(df_drift), use_container_width=True, hide_index=True)
    else:
        st.caption(t("ml.drift_no_snapshot"))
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
            st.error(t("ml.retrain_error"))

signature_footer()
