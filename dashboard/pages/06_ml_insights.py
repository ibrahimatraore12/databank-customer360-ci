"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page ML Insights : version champion, historique des runs, importance des
features, rapport de drift, et bouton de reentrainement force.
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

from config import MLFLOW_EXPERIMENT, MLFLOW_TRACKING_URI  # noqa: E402
from components.charts import bar_chart  # noqa: E402
from components.ui import selecteur_langue, signature_footer, t  # noqa: E402
from ml.evaluate import obtenir_champion_actuel  # noqa: E402

st.set_page_config(page_title="dataBank CI -- ML Insights", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("ml.title"))
st.caption(t("ml.subtitle"))

mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)

champion_version, auc_champion = obtenir_champion_actuel()

if champion_version is None:
    st.info(t("ml.no_champion"))
else:
    col1, col2 = st.columns(2)
    col1.metric(t("ml.champion_version"), champion_version.version)
    col2.metric(t("ml.champion_auc"), f"{auc_champion:.4f}" if auc_champion is not None else "N/A")

    st.subheader(t("ml.history_title"))
    runs = mlflow.search_runs(experiment_names=[MLFLOW_EXPERIMENT])
    colonnes_affichees = [
        c for c in [
            "run_id", "start_time", "metrics.auc_cv_mean", "metrics.auc_cv_std",
            "params.n_observations", "params.n_features",
        ] if c in runs.columns
    ]
    st.dataframe(runs[colonnes_affichees], use_container_width=True, hide_index=True)

    st.subheader(t("ml.feature_importance_title"))
    try:
        importances = mlflow.artifacts.load_dict(
            f"runs:/{champion_version.run_id}/feature_importance_top10.json"
        )
        df_importance = pd.DataFrame(
            {"feature": list(importances.keys()), "importance": list(importances.values())}
        ).sort_values("importance", ascending=True)
        fig = bar_chart(df_importance, "feature", "importance", horizontal=True)
        st.plotly_chart(fig, use_container_width=True)
    except Exception:
        st.info(t("common.no_data"))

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
            from pipelines.run_ml_pipeline import run_ml_pipeline

            run_ml_pipeline()
            st.success(t("ml.retrain_done"))
            st.cache_data.clear()
            st.rerun()
        except Exception as exc:
            st.error(f"{t('ml.retrain_failed')} : {exc}")

signature_footer()
