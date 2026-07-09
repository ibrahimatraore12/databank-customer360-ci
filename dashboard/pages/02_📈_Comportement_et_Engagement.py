"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Comportement et Engagement : activite transactionnelle, adoption
digitale et reponse aux offres.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import (  # noqa: E402
    CRITIQUE, POSITIF, bar_chart, donut_chart, histogramme, ligne_temporelle, scatter_chart,
)
from components.ui import (  # noqa: E402
    charger_customer_360,
    charger_table,
    donnees_disponibles,
    formatter_montant,
    formatter_pourcentage,
    selecteur_langue,
    signature_footer,
    t,
)

# Seuil de dormance digitale (client avec l app mais inactif depuis plus de
# X jours) -- plus court que le seuil de churn (60j) : un signal precoce.
# Digital dormancy threshold (customer with the app but inactive for more
# than X days) -- shorter than the churn threshold (60d): an early signal.
SEUIL_DORMANCE_JOURS = 30
SEUIL_ALERTE_DORMANCE_PCT = 20.0

st.set_page_config(page_title="dataBank CI -- Comportement et Engagement", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("engagement.title"))
st.caption(t("engagement.subtitle"))
st.info(
    "Analysez comment vos clients utilisent leurs produits bancaires. "
    "Identifiez les tendances d activité, l adoption des canaux digitaux "
    "et les comportements transactionnels clés."
)

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360()
    transactions = charger_table("stg_transactions", schema="main_staging")
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()

# --- KPIs ---
volume_total = int(df["nb_transactions"].sum())
montant_total = df["montant_entrant_xof"].sum() + df["montant_sortant_xof"].sum()
panier_moyen = montant_total / volume_total if volume_total else 0
taux_digital = 100 * (df["nb_canaux_digitaux_actifs"] > 0).mean()
taux_mobile_money = 100 * df["mobile_money_linked"].mean()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Volume total transactions", f"{volume_total:,}".replace(",", " "))
col2.metric("Panier moyen", formatter_montant(panier_moyen))
col3.metric("Taux adoption digitale", formatter_pourcentage(taux_digital, 0))
col4.metric("Taux mobile money", formatter_pourcentage(taux_mobile_money, 0))

# --- Alerte clients dormants digitaux ---
# --- Digital dormant customers alert ---
utilisateurs_app = df[df["mobile_app_active"]]
dormants = utilisateurs_app[utilisateurs_app["recence_jours"] > SEUIL_DORMANCE_JOURS]
pct_dormants = 100 * len(dormants) / len(utilisateurs_app) if len(utilisateurs_app) else 0
if pct_dormants > SEUIL_ALERTE_DORMANCE_PCT:
    st.info(
        f"📱 {len(dormants)} clients ont l application mais ne l utilisent pas. "
        "Recommandation : campagne d activation digitale ciblée."
    )

# --- Courbe d evolution mensuelle des transactions ---
# --- Monthly transaction volume trend ---
transactions = transactions.copy()
transactions["mois"] = transactions["txn_datetime"].dt.to_period("M").astype(str)
evolution = transactions.groupby("mois").size().reset_index(name="nb_transactions")
fig = ligne_temporelle(
    evolution, "mois", "nb_transactions",
    titre="Évolution mensuelle du volume de transactions", annoter_dernier_point=True,
)
st.plotly_chart(fig, use_container_width=True)

# --- Scatter recence vs score digital, zones annotees ---
# --- Recency vs digital score scatter, annotated zones ---
zones = [
    {
        "x0": 60, "x1": max(df["recence_jours"].max() * 1.1, 61), "y0": 0, "y1": 40,
        "couleur": CRITIQUE, "texte": "Clients inactifs à risque",
    },
    {
        "x0": 0, "x1": 30, "y0": 60, "y1": 100,
        "couleur": POSITIF, "texte": "Clients engagés et digitaux",
    },
]
fig = scatter_chart(
    df, "recence_jours", "score_digital", couleur="segment",
    titre="Récence transactionnelle vs adoption digitale", zones=zones,
)
st.plotly_chart(fig, use_container_width=True)

# --- Complements : distribution du score digital et canal prefere ---
# --- Supplementary: digital score distribution and preferred channel ---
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
