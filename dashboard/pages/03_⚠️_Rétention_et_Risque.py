"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Retention et Risque : churn, delinquance et reclamations ouvertes.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import (  # noqa: E402
    ATTENTION, COULEURS_SENTIMENT, CRITIQUE, INFO, POSITIF, bar_chart, donut_chart,
)
from components.ui import (  # noqa: E402
    calculer_score_risque,
    carte_kpi_coloree,
    charger_customer_360_scored,
    charger_nba,
    charger_table,
    donnees_disponibles,
    libelle,
    selecteur_langue,
    signature_footer,
    t,
)

# Tolerance business : au-dela de ces volumes, le KPI affiche un delta
# negatif (rouge) pour signaler un ecart par rapport a l objectif interne.
# Business tolerance: beyond these counts, the KPI shows a negative
# (red) delta to flag a gap versus the internal target.
SEUIL_CHURN_ACCEPTABLE = 3
SEUIL_DELINQUANCE_ACCEPTABLE = 2

COULEURS_SCORE_RISQUE = {"Faible": POSITIF, "Modéré": ATTENTION, "Élevé": CRITIQUE}


def _bucket_risque(score):
    if score > 70:
        return "Élevé"
    if score >= 40:
        return "Modéré"
    return "Faible"


def _fond_ligne(row):
    if row["_score_risque"] > 70:
        return ["background-color: #FFF0F0"] * len(row)
    if row["_score_risque"] >= 40:
        return ["background-color: #FFF8F0"] * len(row)
    return [""] * len(row)


st.set_page_config(page_title="dataBank CI -- Rétention et Risque", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("retention.title"))
st.caption(t("retention.subtitle"))
st.info(
    "Identifiez les clients présentant des signaux d attrition imminente. "
    "Priorisez vos actions avant qu un client ne parte vers un concurrent. "
    "Chaque alerte inclut une recommandation d action concrète."
)

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360_scored()
    nba = charger_nba()
    complaints = charger_table("stg_complaints", schema="main_staging")
    interactions = charger_table("stg_interactions", schema="main_staging")
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()

df["_score_risque"] = calculer_score_risque(df)

# --- KPIs colores ---
nb_churn = int(df["churn_flag"].sum())
nb_delinquent = int(df["flag_risque_delinquance"].sum())
nb_reclamations_ouvertes = int(df["nb_reclamations_ouvertes"].sum())

col1, col2, col3 = st.columns(3)
with col1:
    carte_kpi_coloree(
        "🔴 Clients à risque de départ", nb_churn, CRITIQUE,
        f"{nb_churn - SEUIL_CHURN_ACCEPTABLE:+d} vs seuil acceptable ({SEUIL_CHURN_ACCEPTABLE})",
    )
with col2:
    delta_delinquance = nb_delinquent - SEUIL_DELINQUANCE_ACCEPTABLE
    carte_kpi_coloree(
        "🟠 Clients en risque de délinquance", nb_delinquent, ATTENTION,
        f"{delta_delinquance:+d} vs seuil acceptable ({SEUIL_DELINQUANCE_ACCEPTABLE})",
    )
with col3:
    carte_kpi_coloree("🔵 Réclamations ouvertes", nb_reclamations_ouvertes, INFO)

# --- Alerte critique : client VIP (Premier) en risque de depart ---
# --- Critical alert: VIP (Premier) customer at risk of leaving ---
vip_a_risque = df[(df["segment"] == "Premier") & (df["churn_flag"])]
if not vip_a_risque.empty:
    st.error(
        f"🚨 ALERTE PRIORITAIRE : {len(vip_a_risque)} client(s) VIP (segment Premier) "
        "montrent des signaux de départ. Intervention conseiller recommandée sous 48h."
    )

# --- Tableau clients a risque (fond colore, tri decroissant, export CSV) ---
# --- At-risk customers table (colored background, sorted, CSV export) ---
st.subheader(t("retention.table_at_risk"))
a_risque = df[df["_score_risque"] >= 40].merge(
    nba[["customer_id", "action_recommandee"]], on="customer_id", how="left",
)
a_risque = a_risque.sort_values("_score_risque", ascending=False)

tableau_affiche = pd.DataFrame({
    "Nom": a_risque["full_name"],
    "Segment": a_risque["segment"],
    "Score de risque": a_risque["_score_risque"].round(0).astype(int),
    "Jours inactif": a_risque["recence_jours"],
    "Réclamations": a_risque["nb_reclamations_ouvertes"].astype(int),
    "Action recommandée": a_risque["action_recommandee"],
    "_score_risque": a_risque["_score_risque"],
})

if tableau_affiche.empty:
    st.caption("Aucun client au-dessus du seuil de risque modéré actuellement.")
else:
    style = tableau_affiche.style.apply(_fond_ligne, axis=1).hide(axis="columns", subset=["_score_risque"])
    st.dataframe(style, use_container_width=True, hide_index=True)
    st.download_button(
        "📥 Exporter la liste",
        data=tableau_affiche.drop(columns="_score_risque").to_csv(index=False).encode("utf-8"),
        file_name="clients_a_risque.csv",
        mime="text/csv",
    )

# --- Histogramme distribution du score de risque (colore par bucket) ---
# --- Risk score distribution histogram (colored by bucket) ---
df["_bucket_risque"] = df["_score_risque"].apply(_bucket_risque)
distribution = (
    df["_bucket_risque"].value_counts().reindex(["Faible", "Modéré", "Élevé"], fill_value=0)
    .reset_index()
)
distribution.columns = ["bucket", "nb_clients"]
fig = bar_chart(
    distribution, "bucket", "nb_clients",
    titre="Distribution du score de risque", couleurs=COULEURS_SCORE_RISQUE,
)
st.plotly_chart(fig, use_container_width=True)

col_a, col_b = st.columns(2)
with col_a:
    par_categorie = complaints.groupby("category").size().reset_index(name="nb_reclamations")
    fig = bar_chart(
        par_categorie.sort_values("nb_reclamations", ascending=True),
        "category", "nb_reclamations", titre="Réclamations par catégorie", horizontal=True,
    )
    st.plotly_chart(fig, use_container_width=True)
with col_b:
    interactions = interactions.copy()
    interactions["sentiment"] = interactions["sentiment"].map(libelle)
    sentiment_counts = interactions.groupby("sentiment").size().reset_index(name="nb_interactions")
    fig = donut_chart(
        sentiment_counts, "sentiment", "nb_interactions",
        titre="Répartition du sentiment client", couleurs=COULEURS_SENTIMENT,
    )
    st.plotly_chart(fig, use_container_width=True)

signature_footer()
