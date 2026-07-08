"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Retention : churn, delinquance et reclamations ouvertes.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import bar_chart, histogramme  # noqa: E402
from components.ui import (  # noqa: E402
    charger_customer_360, donnees_disponibles, selecteur_langue, signature_footer, t,
)

st.set_page_config(page_title="dataBank CI -- Retention", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("retention.title"))
st.caption(t("retention.subtitle"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

df = charger_customer_360()

col1, col2, col3 = st.columns(3)
col1.metric(t("retention.kpi_churn_rate"), f"{100 * df['churn_flag'].mean():.1f}%")
col2.metric(t("retention.kpi_delinquency_rate"), f"{100 * df['flag_risque_delinquance'].mean():.1f}%")
col3.metric(t("retention.kpi_open_complaints"), int(df["nb_reclamations_ouvertes"].sum()))

col_a, col_b = st.columns(2)
with col_a:
    churn_segment = (
        df.groupby("segment")["churn_flag"].mean().mul(100).round(1).reset_index(name="taux_churn_pct")
        .sort_values("taux_churn_pct", ascending=False)
    )
    fig = bar_chart(churn_segment, "segment", "taux_churn_pct", titre=t("retention.chart_churn_by_segment"))
    st.plotly_chart(fig, use_container_width=True)
with col_b:
    fig = histogramme(df, "recence_jours", titre=t("retention.chart_recency_dist"), nbins=20)
    st.plotly_chart(fig, use_container_width=True)

st.subheader(t("retention.table_at_risk"))
a_risque = df[df["churn_flag"] | df["flag_risque_delinquance"]][
    [
        "customer_id", "full_name", "segment", "risk_band", "churn_flag",
        "recence_jours", "flag_risque_delinquance", "dpd_max", "nb_reclamations_ouvertes",
    ]
].sort_values(["flag_risque_delinquance", "churn_flag"], ascending=False)
st.dataframe(a_risque, use_container_width=True, hide_index=True)

signature_footer()
