"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Vue Client 360 : fiche complete d'un client selectionne.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import ATTENTION, COULEURS_SENTIMENT, CRITIQUE, INFO, POSITIF, PREMIUM  # noqa: E402
from components.charts import gauge_risque, sparkline  # noqa: E402
from components.ui import (  # noqa: E402
    badge_html,
    calculer_score_risque,
    charger_customer_360_scored,
    charger_nba,
    charger_table,
    donnees_disponibles,
    formatter_montant,
    formatter_score,
    libelle,
    selecteur_langue,
    signature_footer,
    t,
)

COULEURS_SEGMENT = {"Mass": INFO, "Affluent": POSITIF, "Premier": PREMIUM, "Youth": ATTENTION}
COULEURS_RISK_BAND = {libelle("Low"): POSITIF, libelle("Medium"): ATTENTION, libelle("High"): CRITIQUE}

st.set_page_config(page_title="dataBank CI -- Vue Client 360°", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("client360.title"))
st.caption(t("client360.subtitle"))
st.info(
    "Accédez à la fiche complète de chaque client : situation financière, "
    "comportement transactionnel, engagement digital et recommandation "
    "personnalisée du modèle IA."
)

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360_scored()
    nba = charger_nba()
    transactions = charger_table("stg_transactions", schema="main_staging")
    interactions = charger_table("stg_interactions", schema="main_staging")
except Exception:
    st.error("Données non disponibles. Veuillez contacter l administrateur.")
    st.stop()

df["_score_risque"] = calculer_score_risque(df)

options = df["full_name"] + " (Réf. " + df["customer_id"] + ")"
choix = st.selectbox(t("client360.select_customer"), options)
if not choix:
    st.info(t("client360.no_customer_selected"))
    st.stop()

customer_id = choix.split("Réf. ")[1].rstrip(")")
client = df[df["customer_id"] == customer_id].iloc[0]
recommandation = nba[nba["customer_id"] == customer_id]

# --- 3 colonnes : profil, situation financiere, score de risque ---
# --- 3 columns: profile, financial position, risk score ---
col1, col2, col3 = st.columns(3)

with col1:
    st.markdown(f"#### {client['full_name']}")
    badges = " ".join([
        badge_html(client["segment"], COULEURS_SEGMENT.get(client["segment"], INFO)),
        badge_html(libelle(client["risk_band"]), COULEURS_RISK_BAND.get(libelle(client["risk_band"]), INFO)),
    ])
    st.markdown(badges, unsafe_allow_html=True)
    st.write("")
    st.caption(f"📍 {client['city']}, {client['district']}")
    st.caption(f"📅 Ancienneté : {int(client['anciennete_jours'])} jours")
    st.caption(f"📞 Canal principal : {client['preferred_channel']}")
    st.caption(f"💼 {client['occupation']} · Agence {client['branch_name']}")

with col2:
    st.markdown("#### Situation financière")
    nb_produits = int(client["nb_comptes"] + client["nb_cartes"] + client["nb_prets"])
    st.metric("Solde total", formatter_montant(client["solde_total_xof"]))
    st.metric("Revenu mensuel", formatter_montant(client["monthly_income_xof"]))
    col2a, col2b = st.columns(2)
    col2a.metric("Produits détenus", nb_produits)
    col2b.metric("Salaire domicilié", "Oui" if client["salaire_domicilie"] else "Non")

with col3:
    st.markdown("#### Score de risque")
    st.plotly_chart(gauge_risque(client["_score_risque"]), use_container_width=True)
    st.markdown(formatter_score(client["_score_risque"]), unsafe_allow_html=True)

st.divider()

# --- Recommandation IA, encadre colore selon l urgence ---
# --- AI recommendation, box colored by urgency ---
st.markdown("#### Recommandation IA")
if recommandation.empty:
    st.info(t("common.no_data"))
else:
    priorite = int(recommandation.iloc[0]["priorite"])
    action = recommandation.iloc[0]["action_recommandee"]
    if priorite <= 3:
        st.error(f"🚨 **Urgence critique** -- {action}")
    elif priorite <= 6:
        st.warning(f"⚠️ **Action recommandée** -- {action}")
    else:
        st.success(f"✅ **Opportunité** -- {action}")

st.divider()

# --- Sparkline transactions 6 derniers mois ---
# --- Sparkline: transactions over the last 6 months ---
col_g, col_h = st.columns([2, 1])
with col_g:
    st.markdown("#### Activité transactionnelle -- 6 derniers mois")
    txn_client = transactions[transactions["customer_id"] == customer_id].copy()
    if txn_client.empty:
        st.caption("Aucune transaction enregistrée.")
    else:
        date_reference = transactions["txn_datetime"].max()
        six_mois = date_reference - pd.DateOffset(months=6)
        txn_recentes = txn_client[txn_client["txn_datetime"] >= six_mois].copy()
        txn_recentes["mois"] = txn_recentes["txn_datetime"].dt.to_period("M").astype(str)
        evolution = txn_recentes.groupby("mois").size().reset_index(name="nb_transactions")
        if evolution.empty:
            st.caption("Aucune transaction sur les 6 derniers mois.")
        else:
            st.plotly_chart(sparkline(evolution, "mois", "nb_transactions"), use_container_width=True)

    st.markdown("#### Produits détenus")
    st.write(
        f"💳 **{int(client['nb_cartes'])}** carte(s) · "
        f"🏠 **{int(client['nb_prets'])}** prêt(s) · "
        f"💰 **{int(client['nb_comptes'])}** compte(s)"
    )

with col_h:
    st.markdown("#### Dernières interactions")
    inter_client = interactions[interactions["customer_id"] == customer_id].sort_values(
        "interaction_datetime", ascending=False,
    ).head(5)
    if inter_client.empty:
        st.caption("Aucune interaction enregistrée.")
    else:
        for _, ligne in inter_client.iterrows():
            sentiment_fr = libelle(ligne["sentiment"])
            couleur = COULEURS_SENTIMENT.get(sentiment_fr, INFO)
            date_txt = ligne["interaction_datetime"].strftime("%d/%m/%Y")
            st.markdown(
                f"{badge_html(sentiment_fr, couleur)} **{ligne['topic']}** -- {date_txt}",
                unsafe_allow_html=True,
            )

signature_footer()
