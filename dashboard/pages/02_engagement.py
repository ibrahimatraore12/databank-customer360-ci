"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Engagement : adoption digitale, interactions et reponse aux offres.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import bar_chart, donut_chart, histogramme  # noqa: E402
from components.ui import (  # noqa: E402
    charger_customer_360, donnees_disponibles, selecteur_langue, signature_footer, t,
)

st.set_page_config(page_title="dataBank CI -- Engagement", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("engagement.title"))
st.caption(t("engagement.subtitle"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

df = charger_customer_360()

col1, col2, col3, col4 = st.columns(4)
col1.metric(t("engagement.kpi_avg_digital_score"), f"{df['score_digital'].mean():.0f}")
col2.metric(
    t("engagement.kpi_pct_digital_active"),
    f"{100 * (df['nb_canaux_digitaux_actifs'] > 0).mean():.0f}%",
)
col3.metric(t("engagement.kpi_avg_interactions"), f"{df['nb_interactions'].mean():.1f}")
negatif_pct = (
    100 * df["nb_interactions_negatives"].sum() / max(df["nb_interactions"].sum(), 1)
)
col4.metric(t("engagement.kpi_negative_sentiment_rate"), f"{negatif_pct:.1f}%")

col_a, col_b = st.columns(2)
with col_a:
    fig = histogramme(df, "score_digital", titre=t("engagement.chart_digital_score_dist"), nbins=4)
    st.plotly_chart(fig, use_container_width=True)
with col_b:
    canal = df.groupby("preferred_channel").size().reset_index(name="nb_clients")
    fig = donut_chart(canal, "preferred_channel", "nb_clients", titre=t("engagement.chart_channel_pref"))
    st.plotly_chart(fig, use_container_width=True)

col_c, col_d = st.columns(2)
with col_c:
    offres = (
        df.groupby("segment")["taux_acceptation_offres_pct"].mean().reset_index()
        .sort_values("taux_acceptation_offres_pct", ascending=False)
    )
    fig = bar_chart(
        offres, "segment", "taux_acceptation_offres_pct", titre=t("engagement.chart_offers_acceptance"),
    )
    st.plotly_chart(fig, use_container_width=True)
with col_d:
    reclamations = df[df["nb_reclamations"] > 0]
    if not reclamations.empty:
        severite = (
            reclamations.assign(a_severe=reclamations["nb_reclamations_severes"] > 0)
            .groupby("a_severe").size().reset_index(name="nb_clients")
        )
        fig = donut_chart(severite, "a_severe", "nb_clients", titre=t("engagement.chart_complaints_severity"))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info(t("common.no_data"))

signature_footer()
