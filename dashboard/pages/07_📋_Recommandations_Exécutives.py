"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Recommandations Executives : synthese pour comite de direction --
situation actuelle (KPIs RAG), 5 recommandations chiffrees issues de
l'ontologie (Etape 3), feuille de route a 90 jours.

# PORTEE : cette page ne s'appuie QUE sur les 140 clients reels
# (is_synthetic=False). Les 400 clients synthetiques ne representent pas
# un portefeuille reel -- les melanger ici tromperait un comite de
# direction sur la taille et la composition reelles du portefeuille.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.ui import (  # noqa: E402
    carte_kpi_coloree,
    charger_customer_360,
    donnees_disponibles,
    formatter_montant,
    formatter_pourcentage,
    injecter_css_global,
    logo_sidebar,
    selecteur_langue,
    signature_footer,
    t,
    titre_page,
)

CRITIQUE = "#E63946"
ATTENTION = "#F4A261"
INFO = "#457B9D"
POSITIF = "#2A9D8F"


def _carte_recommandation(
    titre: str, metrique: str, action: str, responsable: str,
    delai: str, impact: str = None, couleur: str = INFO,
) -> None:
    # Carte HTML autonome (pas de dependance a carte_kpi_coloree, qui est
    # concue pour un chiffre unique, pas un bloc texte multi-lignes).
    # Standalone HTML card (not reusing carte_kpi_coloree, which is built
    # for a single number, not a multi-line text block).
    impact_html = ""
    if impact:
        impact_html = f'<div style="margin-top:8px; font-weight:600; color:{couleur};">{impact}</div>'
    st.markdown(
        f"""
        <div style="background-color:#FFFFFF; border-left:5px solid {couleur};
                    border-radius:8px; padding:18px 22px; margin-bottom:16px;
                    box-shadow:0 2px 8px rgba(0,0,0,0.06);">
          <div style="font-size:1.1rem; font-weight:700; color:#1A1A2E; margin-bottom:6px;">{titre}</div>
          <div style="font-size:0.95rem; color:#333; margin-bottom:8px;">{metrique}</div>
          <div style="font-size:0.9rem; color:#333;"><strong>Action :</strong> {action}</div>
          <div style="font-size:0.85rem; color:#666; margin-top:4px;">{responsable} &middot; {delai}</div>
          {impact_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


st.set_page_config(page_title="dataBank CI -- Recommandations Exécutives", page_icon="📋", layout="wide")
injecter_css_global()
logo_sidebar()
selecteur_langue()

titre_page(t("reco.title"), t("reco.subtitle"))
st.info(t("reco.intro"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

try:
    df = charger_customer_360()
except Exception:
    st.error(t("common.data_error"))
    st.stop()

df_reel = df.loc[~df["is_synthetic"]].copy()
st.caption(t("reco.note_scope"))

# =====================================================================
# SECTION 1 -- Situation actuelle (KPIs RAG)
# =====================================================================
st.subheader(t("reco.section1_title"))

taux_churn = df_reel["churn_flag"].mean() * 100
taux_delinquance = df_reel["flag_risque_delinquance"].mean() * 100
nbi_total = df_reel["nbi_estime_xof"].sum()
n_hvar = int(df_reel["is_high_value_at_risk"].sum())

col1, col2, col3, col4 = st.columns(4)
with col1:
    carte_kpi_coloree(
        t("reco.kpi_churn"), formatter_pourcentage(taux_churn), CRITIQUE, t("reco.kpi_churn_delta"),
    )
with col2:
    carte_kpi_coloree(t("reco.kpi_delinquency"), formatter_pourcentage(taux_delinquance), ATTENTION)
with col3:
    carte_kpi_coloree(t("reco.kpi_nbi"), formatter_montant(nbi_total), INFO)
with col4:
    carte_kpi_coloree(t("reco.kpi_hvar"), str(n_hvar), CRITIQUE)

st.divider()

# =====================================================================
# SECTION 2 -- 5 recommandations prioritaires (issues de l'ontologie, Etape 3)
# =====================================================================
st.subheader(t("reco.section2_title"))

# --- Reco 1 : HIGH_VALUE_AT_RISK ---
nbi_hvar = df_reel.loc[df_reel["is_high_value_at_risk"], "nbi_estime_xof"].sum()
_carte_recommandation(
    t("reco.card1_title"),
    t("reco.card1_metric", n=n_hvar, nbi=formatter_montant(nbi_hvar)),
    t("reco.card1_action"), t("reco.card1_owner"), t("reco.card1_delay"),
    impact=f"💰 {formatter_montant(nbi_hvar)}", couleur=CRITIQUE,
)

# --- Reco 2 : COMPLAINTS_DRIVEN_CHURN_RISK ---
n_complaints_risk = int(df_reel["is_complaints_driven_churn_risk"].sum())
metrique_reco2 = (
    t("reco.card2_metric_zero") if n_complaints_risk == 0 else t("reco.card2_metric", n=n_complaints_risk)
)
_carte_recommandation(
    t("reco.card2_title"), metrique_reco2,
    t("reco.card2_action"), t("reco.card2_owner"), t("reco.card2_delay"),
    couleur=ATTENTION,
)

# --- Reco 3 : DIGITALLY_DORMANT_SALARY ---
n_dormant = int(df_reel["is_digitally_dormant_salary"].sum())
_carte_recommandation(
    t("reco.card3_title"), t("reco.card3_metric", n=n_dormant),
    t("reco.card3_action"), t("reco.card3_owner"), t("reco.card3_delay"),
    impact=t("reco.card3_impact_note"), couleur=INFO,
)

# --- Reco 4 : CROSS_SELL_PRIME_TARGET ---
# Impact plancher (conservateur) : frais de tenue de compte estimes sur un
# nouveau produit credit, sans compter la marge d'interet (non chiffree
# pour rester prudent -- voir NBI_FRAIS_TENUE_COMPTE_XOF, src/data_enrichment.py).
FRAIS_TENUE_COMPTE_XOF = 15_000
n_cross_sell = int(df_reel["is_cross_sell_prime_target"].sum())
impact_cross_sell = n_cross_sell * FRAIS_TENUE_COMPTE_XOF
_carte_recommandation(
    t("reco.card4_title"), t("reco.card4_metric", n=n_cross_sell),
    t("reco.card4_action"), t("reco.card4_owner"), t("reco.card4_delay"),
    impact=t("reco.card4_impact", impact=formatter_montant(impact_cross_sell)), couleur=POSITIF,
)

# --- Reco 5 : SALARY_UPSELL_OPPORTUNITY ---
# Impact mesure (pas suppose) : ecart de NBI moyen reel entre clients
# salaire-domicilie et non-domicilie, applique aux candidats identifies.
nbi_domicilie = df_reel.loc[df_reel["salaire_domicilie"], "nbi_estime_xof"].mean()
nbi_non_domicilie = df_reel.loc[~df_reel["salaire_domicilie"], "nbi_estime_xof"].mean()
ecart_nbi = nbi_domicilie - nbi_non_domicilie
n_salary_upsell = int(df_reel["is_salary_upsell_opportunity"].sum())
impact_salary = n_salary_upsell * ecart_nbi
_carte_recommandation(
    t("reco.card5_title"), t("reco.card5_metric", n=n_salary_upsell),
    t("reco.card5_action"), t("reco.card5_owner"), t("reco.card5_delay"),
    impact=t("reco.card5_impact", ecart=formatter_montant(ecart_nbi), impact=formatter_montant(impact_salary),
             n=n_salary_upsell),
    couleur=POSITIF,
)

st.divider()

# =====================================================================
# SECTION 3 -- Feuille de route a 90 jours
# =====================================================================
st.subheader(t("reco.section3_title"))
st.markdown(t("reco.roadmap_30", n_hvar=n_hvar))
st.markdown(t("reco.roadmap_60", n_cross=n_cross_sell))
st.markdown(t("reco.roadmap_90", taux_churn=formatter_pourcentage(taux_churn)))

signature_footer()
