"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Portefeuille : repartition et sante financiere du portefeuille client.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import bar_chart, donut_chart  # noqa: E402
from components.ui import (  # noqa: E402
    charger_customer_360,
    charger_segments,
    donnees_disponibles,
    selecteur_langue,
    signature_footer,
    t,
)

st.set_page_config(page_title="dataBank CI -- Portfolio", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("portfolio.title"))
st.caption(t("portfolio.subtitle"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

df = charger_customer_360()
segments = charger_segments()

col1, col2, col3 = st.columns(3)
col1.metric(t("portfolio.kpi_total_clients"), len(df))
col2.metric(t("portfolio.kpi_avg_balance"), f"{df['solde_total_xof'].mean():,.0f}")
col3.metric(t("portfolio.kpi_avg_income"), f"{df['monthly_income_xof'].mean():,.0f}")

col_a, col_b = st.columns(2)
with col_a:
    fig = donut_chart(segments, "segment", "nb_clients", titre=t("portfolio.chart_segment_distribution"))
    st.plotly_chart(fig, use_container_width=True)
with col_b:
    risk_counts = df.groupby("risk_band").size().reset_index(name="nb_clients")
    fig = donut_chart(risk_counts, "risk_band", "nb_clients", titre=t("portfolio.chart_risk_band"))
    st.plotly_chart(fig, use_container_width=True)

fig = bar_chart(
    segments.sort_values("solde_moyen_xof", ascending=False),
    "segment", "solde_moyen_xof",
    titre=t("portfolio.chart_balance_by_segment"),
)
st.plotly_chart(fig, use_container_width=True)

st.subheader(t("portfolio.table_segments"))
st.dataframe(segments, use_container_width=True, hide_index=True)

signature_footer()
