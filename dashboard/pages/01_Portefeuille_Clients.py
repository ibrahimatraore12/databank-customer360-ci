"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Portefeuille Clients : repartition et sante financiere du portefeuille.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import (  # noqa: E402
    ATTENTION, CRITIQUE, INFO, POSITIF, PREMIUM, bar_chart, donut_chart,
)
from components.ui import (  # noqa: E402
    charger_customer_360,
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
    df = charger_customer_360()
    segments = charger_segments()
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()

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
