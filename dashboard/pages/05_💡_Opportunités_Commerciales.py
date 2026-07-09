"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Opportunites Commerciales : moteur Next Best Action (NBA) applique aux
opportunites de vente croisee, avec valeur potentielle et probabilite
d acceptation par client.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import bar_chart  # noqa: E402
from components.ui import (  # noqa: E402
    charger_customer_360,
    charger_nba,
    charger_table,
    donnees_disponibles,
    formatter_montant,
    formatter_pourcentage,
    injecter_css_global,
    label,
    logo_sidebar,
    nettoyer_colonnes,
    selecteur_langue,
    signature_footer,
    t,
    titre_page,
)

# Priorites NBA qui representent une opportunite commerciale (cross-sell),
# a l exclusion du recouvrement/reclamation/retention/onboarding (1-4) et
# du "maintien de la relation" sans action (8) -- voir dbt marts/nba.sql.
# NBA priorities that represent a commercial opportunity (cross-sell),
# excluding recovery/complaint/retention/onboarding (1-4) and "maintain
# the relationship" with no action (8) -- see dbt marts/nba.sql.
st.set_page_config(page_title="dataBank CI -- Opportunités Commerciales", page_icon="🏦", layout="wide")
injecter_css_global()
logo_sidebar()
selecteur_langue()

PRIORITES_OPPORTUNITE = {
    5: t("crosssell.offer_personal_loan"),
    6: t("crosssell.offer_bank_card"),
    7: t("crosssell.offer_personalized"),
}

titre_page(t("crosssell.title"), t("crosssell.subtitle"))
st.info(t("crosssell.intro"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360()
    nba = charger_nba()
    offers = charger_table("stg_offers", schema="main_staging")
except Exception:
    st.error(t("common.data_error"))
    st.stop()

# --- Probabilite d acceptation et valeur potentielle par client ---
# --- Acceptance probability and potential value per customer ---
# A defaut d historique personnel, on retombe sur la moyenne du segment :
# Falling back to the segment average when there's no personal history:
moyenne_taux_segment = df.groupby("segment")["taux_acceptation_offres_pct"].transform("mean")
df["probabilite_acceptation"] = df["taux_acceptation_offres_pct"].fillna(moyenne_taux_segment)

valeur_par_client = offers.groupby("customer_id")["expected_value_xof"].mean()
df["valeur_potentielle"] = df["customer_id"].map(valeur_par_client)
moyenne_valeur_segment = df.groupby("segment")["valeur_potentielle"].transform("mean")
df["valeur_potentielle"] = df["valeur_potentielle"].fillna(moyenne_valeur_segment)

opportunites = df.merge(
    nba[["customer_id", "priorite"]], on="customer_id",
).query("priorite in @PRIORITES_OPPORTUNITE")
opportunites = opportunites.copy()
opportunites["offre_recommandee"] = opportunites["priorite"].map(PRIORITES_OPPORTUNITE)

# --- Filtres ---
col_f1, col_f2, col_f3 = st.columns(3)
segments_choisis = col_f1.multiselect(
    t("crosssell.filter_segment"), sorted(df["segment"].unique()), default=[],
)
villes_choisies = col_f2.multiselect(t("crosssell.filter_city"), sorted(df["city"].unique()), default=[])
offres_choisies = col_f3.multiselect(
    t("crosssell.filter_offer_type"), list(PRIORITES_OPPORTUNITE.values()), default=[],
)

filtrees = opportunites
if segments_choisis:
    filtrees = filtrees[filtrees["segment"].isin(segments_choisis)]
if villes_choisies:
    filtrees = filtrees[filtrees["city"].isin(villes_choisies)]
if offres_choisies:
    filtrees = filtrees[filtrees["offre_recommandee"].isin(offres_choisies)]

# --- KPI et encadre recapitulatif ---
# --- KPI and summary box ---
valeur_totale = filtrees["valeur_potentielle"].sum()
st.metric(t("crosssell.kpi_total_value"), formatter_montant(valeur_totale))
st.success(t("crosssell.summary_success", valeur=formatter_montant(valeur_totale), nb=len(filtrees)))

st.divider()

# --- Taux de conversion historique par type d offre ---
# --- Historical conversion rate by offer type ---
conversion = (
    offers.groupby("offer_type")["accepted_flag"].mean().mul(100).round(1)
    .reset_index(name="taux_conversion_pct").sort_values("taux_conversion_pct")
)
conversion_aff = nettoyer_colonnes(conversion)
fig = bar_chart(
    conversion_aff, label("offer_type"), label("taux_conversion_pct"),
    titre=t("crosssell.chart_conversion_by_offer"), horizontal=True,
)
st.plotly_chart(fig, use_container_width=True)

st.divider()

# --- Tableau des opportunites, colore par score de confiance ---
# --- Opportunities table, colored by confidence score ---
st.subheader(t("crosssell.table_title"))
tableau = pd.DataFrame({
    t("common.col_name"): filtrees["full_name"],
    t("common.col_segment"): filtrees["segment"],
    t("common.col_offer_recommended"): filtrees["offre_recommandee"],
    t("common.col_acceptance_probability"): filtrees["probabilite_acceptation"].apply(
        lambda v: formatter_pourcentage(v, 0)
    ),
    t("common.col_potential_value"): filtrees["valeur_potentielle"].apply(formatter_montant),
    "_confiance": filtrees["probabilite_acceptation"],
}).sort_values("_confiance", ascending=False)


def _fond_confiance(row):
    if row["_confiance"] > 80:
        return ["background-color: #EAF7F4"] * len(row)
    if row["_confiance"] >= 60:
        return ["background-color: #FDF1E3"] * len(row)
    return ["background-color: #F2F2F0"] * len(row)


if tableau.empty:
    st.caption(t("crosssell.no_results"))
else:
    style = tableau.style.apply(_fond_confiance, axis=1).hide(axis="columns", subset=["_confiance"])
    st.dataframe(style, use_container_width=True, hide_index=True)

signature_footer()
