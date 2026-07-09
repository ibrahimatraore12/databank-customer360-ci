"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Portefeuille Clients : repartition et sante financiere du portefeuille.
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
    ATTENTION, CRITIQUE, INFO, POSITIF, PREMIUM, bar_chart, donut_chart, scatter_chart,
)
from components.ui import (  # noqa: E402
    calculer_score_risque,
    charger_customer_360_scored,
    charger_nba,
    charger_segments,
    donnees_disponibles,
    formatter_montant,
    formatter_pourcentage,
    libelle,
    selecteur_langue,
    signature_footer,
    t,
)

# Seuil au-dela duquel la concentration de clients a risque eleve declenche
# une alerte -- calibre sur la distribution reelle du portefeuille (9/140
# clients High, soit 6,4 %), pas les 10 % parfois cites en regle generale.
# Threshold above which a high-risk client concentration triggers an alert
# -- calibrated on the actual portfolio distribution (9/140 High-risk
# customers, i.e. 6.4%), not the 10% sometimes quoted as a rule of thumb.
SEUIL_ALERTE_RISQUE_ELEVE_PCT = 5.0

COULEURS_SEGMENT = {"Mass": INFO, "Affluent": POSITIF, "Premier": PREMIUM, "Youth": ATTENTION}
COULEURS_RISQUE = {libelle("Low"): POSITIF, libelle("Medium"): ATTENTION, libelle("High"): CRITIQUE}

st.set_page_config(page_title="dataBank CI -- Portefeuille Clients", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("portfolio.title"))
st.caption(t("portfolio.subtitle"))
st.info(
    "Vue consolidée du portefeuille de dataBank CI. Analysez la répartition "
    "par segment, le niveau de risque crédit et la santé financière globale "
    "de vos 140 clients."
)

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360_scored()
    segments = charger_segments()
    nba = charger_nba()
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()

df["_score_risque"] = calculer_score_risque(df)

# --- KPIs ---
col1, col2, col3, col4 = st.columns(4)
col1.metric("🏦 Clients", len(df))
col2.metric("💰 Solde moyen", formatter_montant(df["solde_total_xof"].mean()))
col3.metric("📊 Revenu moyen", formatter_montant(df["monthly_income_xof"].mean()))
col4.metric("⭐ Score digital moyen", f"{df['score_digital'].mean():.0f}")

# --- Alerte risque credit eleve ---
# --- High credit risk alert ---
nb_high = int((df["risk_band"] == "High").sum())
pct_high = 100 * nb_high / len(df)
if pct_high > SEUIL_ALERTE_RISQUE_ELEVE_PCT:
    st.warning(
        f"⚠️ {formatter_pourcentage(pct_high)} de vos clients présentent un risque "
        f"crédit élevé. {nb_high} clients nécessitent une attention particulière."
    )
    clients_a_risque = df[df["risk_band"] == "High"].merge(
        nba[["customer_id", "action_recommandee"]], on="customer_id", how="left",
    ).sort_values("_score_risque", ascending=False)
    with st.expander(f"Voir les {nb_high} clients à surveiller"):
        tableau_risque = pd.DataFrame({
            "Nom": clients_a_risque["full_name"],
            "Segment": clients_a_risque["segment"],
            "Niveau de risque": clients_a_risque["risk_band"].map(libelle),
            "Score de risque": clients_a_risque["_score_risque"].round(0).astype(int),
            "Nombre de produits": (
                clients_a_risque["nb_comptes"]
                + clients_a_risque["nb_cartes"]
                + clients_a_risque["nb_prets"]
            ).astype(int),
            "Action recommandée": clients_a_risque["action_recommandee"],
        })
        st.dataframe(tableau_risque, use_container_width=True, hide_index=True)

# --- Donuts : segment et niveau de risque (couleurs metier, valeurs + %) ---
# --- Donuts: segment and risk level (business colors, values + %) ---
col_a, col_b = st.columns(2)
with col_a:
    fig = donut_chart(
        segments, "segment", "nb_clients",
        titre=t("portfolio.chart_segment_distribution"), couleurs=COULEURS_SEGMENT,
    )
    st.plotly_chart(fig, use_container_width=True)
with col_b:
    risk_counts = df.groupby("risk_band").size().reset_index(name="nb_clients")
    risk_counts["risk_band"] = risk_counts["risk_band"].map(libelle)
    fig = donut_chart(
        risk_counts, "risk_band", "nb_clients",
        titre=t("portfolio.chart_risk_band"), couleurs=COULEURS_RISQUE,
    )
    st.plotly_chart(fig, use_container_width=True)

# --- Clustering visuel : recence transactionnelle vs score de risque ---
# --- Visual clustering: transactional recency vs risk score ---
st.subheader("Segmentation des clients par risque")
recence_max = max(df["recence_jours"].max() * 1.1, 61)
zones = [
    {
        "x0": 60, "x1": recence_max, "y0": 60, "y1": 100,
        "couleur": CRITIQUE, "texte": "Clients à risque immédiat",
    },
    {
        "x0": 30, "x1": 60, "y0": 0, "y1": 100,
        "couleur": ATTENTION, "texte": "Clients à surveiller",
    },
    {
        "x0": 0, "x1": recence_max, "y0": 40, "y1": 60,
        "couleur": ATTENTION, "texte": "",
    },
    {
        "x0": 0, "x1": 30, "y0": 0, "y1": 40,
        "couleur": POSITIF, "texte": "Clients sains et actifs",
    },
]
fig = scatter_chart(
    df.rename(columns={"_score_risque": "score_risque"}), "recence_jours", "score_risque",
    couleur="segment", titre="Récence transactionnelle vs score de risque", zones=zones,
)
st.plotly_chart(fig, use_container_width=True)

# --- Solde moyen par segment (montants FCFA formates sur les barres) ---
# --- Average balance by segment (FCFA-formatted amounts on the bars) ---
segments_tries = segments.sort_values("solde_moyen_xof", ascending=False).copy()
segments_tries["solde_affiche"] = segments_tries["solde_moyen_xof"].apply(formatter_montant)
fig = bar_chart(
    segments_tries, "segment", "solde_moyen_xof",
    titre=t("portfolio.chart_balance_by_segment"), texte_colonne="solde_affiche",
)
st.plotly_chart(fig, use_container_width=True)

st.subheader(t("portfolio.table_segments"))
st.dataframe(segments, use_container_width=True, hide_index=True)

signature_footer()
