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
    injecter_css_global,
    label,
    libelle,
    logo_sidebar,
    nettoyer_colonnes,
    selecteur_langue,
    signature_footer,
    t,
    titre_page,
)

# Tolerance business : au-dela de ces volumes, le KPI affiche un delta
# negatif (rouge) pour signaler un ecart par rapport a l objectif interne.
# Business tolerance: beyond these counts, the KPI shows a negative
# (red) delta to flag a gap versus the internal target.
SEUIL_CHURN_ACCEPTABLE = 3
SEUIL_DELINQUANCE_ACCEPTABLE = 2

COULEURS_SCORE_RISQUE = {libelle("Low"): POSITIF, libelle("Medium"): ATTENTION, libelle("High"): CRITIQUE}


def _bucket_risque(score):
    # Retourne une cle interne independante de la langue (traduite seulement
    # a l'affichage via libelle()) pour que les comparaisons de colonnes
    # restent valables quelle que soit la langue courante.
    # Returns a language-independent internal key (translated only at
    # display time via libelle()) so column comparisons stay valid
    # regardless of the current language.
    if score > 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def _fond_ligne(row):
    if row["_score_risque"] > 70:
        return ["background-color: #FFF0F0"] * len(row)
    if row["_score_risque"] >= 40:
        return ["background-color: #FFF8F0"] * len(row)
    return [""] * len(row)


st.set_page_config(page_title="dataBank CI -- Rétention et Risque", page_icon="🏦", layout="wide")
injecter_css_global()
logo_sidebar()
selecteur_langue()

titre_page(t("retention.title"), t("retention.subtitle"))
st.info(t("retention.intro"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360_scored()
    nba = charger_nba()
    complaints = charger_table("stg_complaints", schema="main_staging")
    interactions = charger_table("stg_interactions", schema="main_staging")
except Exception:
    st.error(t("common.data_error"))
    st.stop()

df["_score_risque"] = calculer_score_risque(df)

# --- KPIs colores ---
nb_churn = int(df["churn_flag"].sum())
nb_delinquent = int(df["flag_risque_delinquance"].sum())
nb_reclamations_ouvertes = int(df["nb_reclamations_ouvertes"].sum())

col1, col2, col3 = st.columns(3)
with col1:
    carte_kpi_coloree(
        t("retention.kpi_card_churn"), nb_churn, CRITIQUE,
        f"{nb_churn - SEUIL_CHURN_ACCEPTABLE:+d} "
        f"{t('retention.kpi_delta_threshold', seuil=SEUIL_CHURN_ACCEPTABLE)}",
    )
with col2:
    delta_delinquance = nb_delinquent - SEUIL_DELINQUANCE_ACCEPTABLE
    carte_kpi_coloree(
        t("retention.kpi_card_delinquency"), nb_delinquent, ATTENTION,
        f"{delta_delinquance:+d} "
        f"{t('retention.kpi_delta_threshold', seuil=SEUIL_DELINQUANCE_ACCEPTABLE)}",
    )
with col3:
    carte_kpi_coloree(t("retention.kpi_card_complaints"), nb_reclamations_ouvertes, INFO)

# --- Alerte critique : client VIP (Premier) en risque de depart ---
# --- Critical alert: VIP (Premier) customer at risk of leaving ---
vip_a_risque = df[(df["segment"] == "Premier") & (df["churn_flag"])]
if not vip_a_risque.empty:
    st.error(t("retention.alert_vip", nb=len(vip_a_risque)))

st.divider()

# --- Tableau clients a risque (fond colore, tri decroissant, export CSV) ---
# --- At-risk customers table (colored background, sorted, CSV export) ---
st.subheader(t("retention.table_at_risk"))
a_risque = df[df["_score_risque"] >= 40].merge(
    nba[["customer_id", "action_recommandee"]], on="customer_id", how="left",
)
a_risque = a_risque.sort_values("_score_risque", ascending=False)

tableau_affiche = pd.DataFrame({
    t("common.col_name"): a_risque["full_name"],
    t("common.col_segment"): a_risque["segment"],
    t("common.col_risk_score"): a_risque["_score_risque"].round(0).astype(int),
    t("common.col_inactive_days"): a_risque["recence_jours"],
    t("common.col_complaints"): a_risque["nb_reclamations_ouvertes"].astype(int),
    t("common.col_recommended_action"): a_risque["action_recommandee"],
    "_score_risque": a_risque["_score_risque"],
})

if tableau_affiche.empty:
    st.caption(t("retention.no_at_risk"))
else:
    style = tableau_affiche.style.apply(_fond_ligne, axis=1).hide(axis="columns", subset=["_score_risque"])
    st.dataframe(style, use_container_width=True, hide_index=True)
    st.download_button(
        t("common.export_list_button"),
        data=tableau_affiche.drop(columns="_score_risque").to_csv(index=False).encode("utf-8"),
        file_name="clients_a_risque.csv",
        mime="text/csv",
    )

st.divider()

# --- Histogramme distribution du score de risque (colore par bucket) ---
# --- Risk score distribution histogram (colored by bucket) ---
df["_bucket_risque"] = df["_score_risque"].apply(_bucket_risque)
distribution = (
    df["_bucket_risque"].value_counts().reindex(["Low", "Medium", "High"], fill_value=0)
    .reset_index()
)
distribution.columns = ["bucket", "nb_clients"]
distribution["bucket"] = distribution["bucket"].map(libelle)
distribution_aff = nettoyer_colonnes(distribution)
fig = bar_chart(
    distribution_aff, label("bucket"), label("nb_clients"),
    titre=t("retention.chart_risk_distribution"), couleurs=COULEURS_SCORE_RISQUE,
)
st.plotly_chart(fig, use_container_width=True)

st.divider()

col_a, col_b = st.columns(2)
with col_a:
    par_categorie = complaints.groupby("category").size().reset_index(name="nb_reclamations")
    par_categorie_aff = nettoyer_colonnes(par_categorie)
    fig = bar_chart(
        par_categorie_aff.sort_values(label("nb_reclamations"), ascending=True),
        label("category"), label("nb_reclamations"),
        titre=t("retention.chart_complaints_by_category"), horizontal=True,
    )
    st.plotly_chart(fig, use_container_width=True)
with col_b:
    interactions = interactions.copy()
    interactions["sentiment"] = interactions["sentiment"].map(libelle)
    sentiment_counts = interactions.groupby("sentiment").size().reset_index(name="nb_interactions")
    sentiment_counts_aff = nettoyer_colonnes(sentiment_counts)
    couleurs_sentiment = {
        libelle("Positive"): COULEURS_SENTIMENT["Positif"],
        libelle("Neutral"): COULEURS_SENTIMENT["Neutre"],
        libelle("Negative"): COULEURS_SENTIMENT["Négatif"],
    }
    fig = donut_chart(
        sentiment_counts_aff, label("sentiment"), label("nb_interactions"),
        titre=t("retention.chart_sentiment_distribution"), couleurs=couleurs_sentiment,
    )
    st.plotly_chart(fig, use_container_width=True)

signature_footer()
