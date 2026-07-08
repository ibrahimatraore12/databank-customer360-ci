"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Client 360 : vue complete d'un client selectionne.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import gauge_score  # noqa: E402
from components.ui import (  # noqa: E402
    charger_customer_360_scored, donnees_disponibles, selecteur_langue, signature_footer, t,
)

st.set_page_config(page_title="dataBank CI -- Client 360", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("client360.title"))
st.caption(t("client360.subtitle"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

df = charger_customer_360_scored()

options = df["customer_id"] + " -- " + df["full_name"]
choix = st.selectbox(t("client360.select_customer"), options)
if not choix:
    st.info(t("client360.no_customer_selected"))
    st.stop()

customer_id = choix.split(" -- ")[0]
client = df[df["customer_id"] == customer_id].iloc[0]

st.subheader(t("client360.section_profile"))
col1, col2, col3, col4 = st.columns(4)
col1.metric("Segment", client["segment"])
col2.metric("Risk band", client["risk_band"])
col3.metric("Age", f"{client['age_ans']:.0f}")
col4.metric("KYC", client["kyc_level"])
st.caption(
    f"{client['full_name']} -- {client['city']}, {client['district']} -- "
    f"{client['occupation']} -- agence {client['branch_name']}"
)

st.divider()
st.subheader(t("client360.section_financial"))
col1, col2, col3 = st.columns(3)
col1.metric("Comptes", int(client["nb_comptes"]))
col2.metric("Solde total (XOF)", f"{client['solde_total_xof']:,.0f}")
col3.metric("Revenu mensuel (XOF)", f"{client['monthly_income_xof']:,.0f}")

st.subheader(t("client360.section_activity"))
col1, col2, col3 = st.columns(3)
col1.metric("Transactions", int(client["nb_transactions"]))
col2.metric("Recence (jours)", int(client["recence_jours"]))
col3.metric("Churn flag", "Oui" if client["churn_flag"] else "Non")

st.subheader(t("client360.section_engagement"))
col1, col2, col3 = st.columns([1, 1, 1])
col1.metric("Interactions", int(client["nb_interactions"]))
col2.metric("Reclamations ouvertes", int(client["nb_reclamations_ouvertes"]))
col3.metric("Offres acceptees", int(client["nb_offres_acceptees"]))
st.plotly_chart(gauge_score(client["score_digital"]), use_container_width=True)

st.subheader(t("client360.section_credit"))
col1, col2, col3 = st.columns(3)
col1.metric("Prets", int(client["nb_prets"]))
col2.metric("DPD max", int(client["dpd_max"]) if pd.notna(client["dpd_max"]) else 0)
col3.metric("Cartes actives", int(client["nb_cartes_actives"]))

st.subheader(t("client360.section_ml"))
score = client.get("score_churn")
if pd.notna(score):
    st.metric("Score de churn (probabilite)", f"{score:.1%}")
else:
    st.info(t("common.no_data"))

signature_footer()
