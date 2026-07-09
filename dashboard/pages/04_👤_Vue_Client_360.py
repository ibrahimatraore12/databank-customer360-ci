"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Vue Client 360 : fiche complete d'un client selectionne.
"""

import sys
from pathlib import Path

import unicodedata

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

COULEURS_SEGMENT = {"Mass": INFO, "Affluent": POSITIF, "Premier": PREMIUM, "Youth": ATTENTION}
COULEURS_RISK_BAND = {libelle("Low"): POSITIF, libelle("Medium"): ATTENTION, libelle("High"): CRITIQUE}
COULEURS_SENTIMENT_AFF = {
    libelle("Positive"): COULEURS_SENTIMENT["Positif"],
    libelle("Neutral"): COULEURS_SENTIMENT["Neutre"],
    libelle("Negative"): COULEURS_SENTIMENT["Négatif"],
}

CHAMPS_RECHERCHE = ["full_name", "customer_id", "city", "segment", "occupation"]


def normaliser(texte: str) -> str:
    # Supprime les accents et met en minuscules pour comparaison
    # Removes accents and lowercases for comparison
    return unicodedata.normalize("NFD", str(texte).lower()).encode("ascii", "ignore").decode("utf-8")


def rechercher_clients(df_clients: pd.DataFrame, terme: str) -> pd.DataFrame:
    # Recherche multi-champs insensible aux accents et a la casse
    # Multi-field search insensitive to accents and case
    if not terme or len(terme.strip()) < 2:
        return df_clients
    terme_norm = normaliser(terme)
    masque = pd.Series(False, index=df_clients.index)
    for champ in CHAMPS_RECHERCHE:
        if champ in df_clients.columns:
            masque |= df_clients[champ].astype(str).apply(normaliser).str.contains(terme_norm, na=False)
    return df_clients[masque]


st.set_page_config(page_title="dataBank CI -- Vue Client 360°", page_icon="🏦", layout="wide")
injecter_css_global()
logo_sidebar()
selecteur_langue()

titre_page(t("client360.title"), t("client360.subtitle"))
st.info(t("client360.intro"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360_scored()
    nba = charger_nba()
    transactions = charger_table("stg_transactions", schema="main_staging")
    interactions = charger_table("stg_interactions", schema="main_staging")
except Exception:
    st.error(t("common.data_error"))
    st.stop()

df["_score_risque"] = calculer_score_risque(df)
df = df.sort_values("full_name")

col_search, col_count = st.columns([4, 1])
with col_search:
    terme = st.text_input(
        label="",
        placeholder=t("client360.search_placeholder"),
        help=t("client360.search_help"),
        key="recherche_client",
    )
df_filtres = rechercher_clients(df, terme)
with col_count:
    st.metric(
        label=t("client360.results_label"), value=len(df_filtres),
        delta=t("client360.results_delta", total=len(df)),
    )

if df_filtres.empty:
    st.error(t("client360.no_result", terme=terme))
    st.stop()

if len(df_filtres) == 1:
    client = df_filtres.iloc[0]
    st.success(t("client360.found_one", nom=client["full_name"], ref=client["customer_id"]))
    customer_id = client["customer_id"]
else:
    df_filtres = df_filtres.copy()
    df_filtres["label_client"] = (
        df_filtres["full_name"] + "  —  Réf. " + df_filtres["customer_id"]
        + "  |  " + df_filtres["city"] + "  ·  " + df_filtres["segment"]
    )
    choix = st.selectbox(
        label=t("client360.matches_label", nb=len(df_filtres)),
        options=df_filtres["label_client"].tolist(),
        help=t("client360.refine_help"),
    )
    customer_id = df_filtres[df_filtres["label_client"] == choix]["customer_id"].iloc[0]
    client_row = df_filtres[df_filtres["customer_id"] == customer_id].iloc[0]
    st.caption(t(
        "client360.caption_location_segment_risk",
        ville=client_row["city"], segment=client_row["segment"],
        risque=libelle(client_row.get("risk_band", "N/A")),
    ))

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
    st.caption(t("client360.caption_seniority", jours=int(client["anciennete_jours"])))
    st.caption(t("client360.caption_channel", canal=client["preferred_channel"]))
    st.caption(t(
        "client360.caption_occupation_branch", occupation=client["occupation"], agence=client["branch_name"],
    ))

with col2:
    st.markdown(f"#### {t('client360.section_financial')}")
    nb_produits = int(client["nb_comptes"] + client["nb_cartes"] + client["nb_prets"])
    st.metric(t("client360.metric_total_balance"), formatter_montant(client["solde_total_xof"]))
    st.metric(t("client360.metric_monthly_income"), formatter_montant(client["monthly_income_xof"]))
    col2a, col2b = st.columns(2)
    col2a.metric(t("client360.metric_products_held"), nb_produits)
    col2b.metric(
        t("client360.metric_salary_domiciled"),
        t("common.yes") if client["salaire_domicilie"] else t("common.no"),
    )

with col3:
    st.markdown(f"#### {t('client360.section_risk_score')}")
    st.plotly_chart(gauge_risque(client["_score_risque"]), use_container_width=True)
    st.markdown(formatter_score(client["_score_risque"]), unsafe_allow_html=True)

st.divider()

# --- Recommandation IA, encadre colore selon l urgence ---
# --- AI recommendation, box colored by urgency ---
st.markdown(f"#### {t('client360.section_ai_recommendation')}")
if recommandation.empty:
    st.info(t("common.no_data"))
else:
    priorite = int(recommandation.iloc[0]["priorite"])
    action = recommandation.iloc[0]["action_recommandee"]
    if priorite <= 3:
        st.error(t("client360.urgency_critical", action=action))
    elif priorite <= 6:
        st.warning(t("client360.action_recommended_box", action=action))
    else:
        st.success(t("client360.opportunity_box", action=action))

st.divider()

# --- Sparkline transactions 6 derniers mois ---
# --- Sparkline: transactions over the last 6 months ---
col_g, col_h = st.columns([2, 1])
with col_g:
    st.markdown(f"#### {t('client360.section_activity_6m')}")
    txn_client = transactions[transactions["customer_id"] == customer_id].copy()
    if txn_client.empty:
        st.caption(t("common.no_transactions"))
    else:
        date_reference = transactions["txn_datetime"].max()
        six_mois = date_reference - pd.DateOffset(months=6)
        txn_recentes = txn_client[txn_client["txn_datetime"] >= six_mois].copy()
        txn_recentes["mois"] = txn_recentes["txn_datetime"].dt.to_period("M").astype(str)
        evolution = txn_recentes.groupby("mois").size().reset_index(name="nb_transactions")
        if evolution.empty:
            st.caption(t("client360.no_recent_transactions"))
        else:
            evolution_aff = nettoyer_colonnes(evolution)
            st.plotly_chart(
                sparkline(evolution_aff, label("mois"), label("nb_transactions")), use_container_width=True,
            )

    st.markdown(f"#### {t('client360.section_products')}")
    st.write(t(
        "client360.products_summary",
        cartes=int(client["nb_cartes"]), prets=int(client["nb_prets"]), comptes=int(client["nb_comptes"]),
    ))

with col_h:
    st.markdown(f"#### {t('client360.section_interactions')}")
    inter_client = interactions[interactions["customer_id"] == customer_id].sort_values(
        "interaction_datetime", ascending=False,
    ).head(5)
    if inter_client.empty:
        st.caption(t("common.no_interactions"))
    else:
        for _, ligne in inter_client.iterrows():
            sentiment_fr = libelle(ligne["sentiment"])
            couleur = COULEURS_SENTIMENT_AFF.get(sentiment_fr, INFO)
            date_txt = ligne["interaction_datetime"].strftime("%d/%m/%Y")
            st.markdown(
                f"{badge_html(sentiment_fr, couleur)} **{ligne['topic']}** -- {date_txt}",
                unsafe_allow_html=True,
            )

signature_footer()
