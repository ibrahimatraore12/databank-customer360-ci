"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page d'accueil du dashboard Streamlit : CSS global, selecteur de langue,
KPIs synthetiques et etat du dernier run du pipeline.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.ui import (  # noqa: E402
    charger_customer_360,
    charger_etat_pipeline,
    donnees_disponibles,
    selecteur_langue,
    signature_footer,
    statut_pipeline,
    t,
)

st.set_page_config(
    page_title="dataBank CI -- Customer 360",
    page_icon="🏦",
    layout="wide",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 2rem; }
      [data-testid="stMetricValue"] { font-size: 1.6rem; }
      footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

selecteur_langue()

st.title(t("home.title"))
st.caption(t("common.app_subtitle"))
st.write(t("home.intro"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
else:
    try:
        df = charger_customer_360()
    except Exception:
        st.error("Données non disponibles. Veuillez contacter l administrateur.")
        st.stop()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t("home.kpi_clients"), len(df))
    col2.metric(t("home.kpi_churn_rate"), f"{100 * df['churn_flag'].mean():.1f}%")
    col3.metric(t("home.kpi_delinquency_rate"), f"{100 * df['flag_risque_delinquance'].mean():.1f}%")
    col4.metric(t("home.kpi_digital_score"), f"{df['score_digital'].mean():.0f}")

st.divider()

st.subheader(t("home.pages_intro"))
st.markdown(
    f"""
- **Portefeuille Clients** -- {t("home.page_portfolio")}
- **Comportement et Engagement** -- {t("home.page_engagement")}
- **Rétention et Risque** -- {t("home.page_retention")}
- **Vue Client 360°** -- {t("home.page_client360")}
- **Opportunités Commerciales** -- {t("home.page_crosssell")}
- **Intelligence Artificielle** -- {t("home.page_ml")}
"""
)

st.divider()

st.subheader(t("home.pipeline_status_title"))
etat = charger_etat_pipeline()
if etat is None:
    st.info(t("home.pipeline_status_unknown"))
else:
    statut_pipeline(etat)

signature_footer()
