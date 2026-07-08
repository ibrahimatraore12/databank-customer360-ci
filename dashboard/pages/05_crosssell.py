"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Cross-sell : moteur Next Best Action (NBA), une recommandation
prioritaire par client.
"""

import sys
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from components.charts import bar_chart  # noqa: E402
from components.ui import (  # noqa: E402
    charger_nba, donnees_disponibles, selecteur_langue, signature_footer, t,
)

st.set_page_config(page_title="dataBank CI -- Cross-sell", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("crosssell.title"))
st.caption(t("crosssell.subtitle"))

if not donnees_disponibles():
    st.warning(t("common.no_data"))
    st.stop()

nba = charger_nba()

repartition = (
    nba.groupby(["priorite", "action_recommandee"]).size().reset_index(name="nb_clients")
    .sort_values("priorite")
)
fig = bar_chart(
    repartition, "action_recommandee", "nb_clients",
    titre=t("crosssell.chart_priority_distribution"), horizontal=True,
)
st.plotly_chart(fig, use_container_width=True)

priorites = sorted(nba["priorite"].unique())
choix = st.multiselect(t("crosssell.filter_priority"), priorites, default=priorites)
nba_filtre = nba[nba["priorite"].isin(choix)].sort_values("priorite")

st.subheader(t("crosssell.table_recommendations"))
st.dataframe(
    nba_filtre[["customer_id", "segment", "priorite", "action_recommandee"]],
    use_container_width=True, hide_index=True,
)

signature_footer()
