"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Composants UI partages par toutes les pages : i18n (FR/EN), cartes
KPI/alerte, signature, et acces aux donnees Gold (DuckDB) + etat du
pipeline.
"""

import json
import sys
from pathlib import Path

import duckdb
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _DASHBOARD_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from config import APP_LANG_DEFAULT, DUCKDB_PATH, PIPELINE_STATE_FILE  # noqa: E402

I18N_DIR = _DASHBOARD_DIR / "i18n"
LANGUES_DISPONIBLES = ["fr", "en"]
NOMS_LANGUES = {"fr": "Francais", "en": "English"}


# ------------------------------------------------------------------
# i18n
# ------------------------------------------------------------------
@st.cache_data
def _charger_traductions(langue):
    chemin = I18N_DIR / f"{langue}.json"
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def init_langue(defaut=None):
    if "langue" not in st.session_state:
        st.session_state["langue"] = defaut or APP_LANG_DEFAULT


def selecteur_langue():
    init_langue()
    st.sidebar.selectbox(
        t("common.language_label"),
        LANGUES_DISPONIBLES,
        format_func=lambda code: NOMS_LANGUES[code],
        key="langue",
    )


def t(cle, **kwargs):
    """Traduit une cle vers la langue courante (session_state['langue'], defaut fr)."""
    langue = st.session_state.get("langue", "fr")
    traductions = _charger_traductions(langue)
    texte = traductions.get(cle, cle)
    return texte.format(**kwargs) if kwargs else texte


# ------------------------------------------------------------------
# Composants
# ------------------------------------------------------------------
def kpi_card(colonne, label_cle, valeur, delta=None, aide=None):
    colonne.metric(label=t(label_cle), value=valeur, delta=delta, help=aide)


def alert_card(message, niveau="info"):
    fonction = {
        "info": st.info, "warning": st.warning, "error": st.error, "success": st.success,
    }.get(niveau, st.info)
    fonction(message)


def signature_footer():
    st.markdown("---")
    st.caption(t("common.footer"))


# ------------------------------------------------------------------
# Donnees (Gold + etat pipeline)
# ------------------------------------------------------------------
def donnees_disponibles():
    return DUCKDB_PATH.exists()


@st.cache_data(ttl=30)
def charger_table(nom_table, schema="main_marts"):
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        return con.execute(f"select * from {schema}.{nom_table}").df()
    finally:
        con.close()


def charger_customer_360():
    return charger_table("customer_360")


def charger_segments():
    return charger_table("segments")


def charger_nba():
    return charger_table("nba")


def charger_ml_scores():
    return charger_table("ml_scores", schema="main_ml")


def charger_customer_360_scored():
    """customer_360 enrichi du score de churn ML (si la table ml_scores existe)."""
    df = charger_customer_360()
    try:
        scores = charger_ml_scores()
        return df.merge(scores[["customer_id", "score_churn"]], on="customer_id", how="left")
    except Exception:
        df["score_churn"] = None
        return df


def charger_etat_pipeline():
    if not PIPELINE_STATE_FILE.exists():
        return None
    with open(PIPELINE_STATE_FILE, encoding="utf-8") as f:
        return json.load(f)
