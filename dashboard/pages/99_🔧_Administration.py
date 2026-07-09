"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Administration (protegee par mot de passe) : statut systeme, mise a
jour des donnees, suivi du modele IA, journal systeme.
"""

import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

import mlflow
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from config import (  # noqa: E402
    ADMIN_PASSWORD, BASE_DIR, LOGS_DIR, MLFLOW_EXPERIMENT, MLFLOW_TRACKING_URI, RAW_DIR, XLSX_FILENAME,
)
from components.ui import (  # noqa: E402
    charger_etat_pipeline,
    formatter_date,
    injecter_css_global,
    logo_sidebar,
    nettoyer_colonnes,
    selecteur_langue,
    signature_footer,
    statut_pipeline,
    t,
    titre_page,
)
from ml.registry import champion_actuel  # noqa: E402
from src.upload import remplacer_dataset, valider_fichier_candidat  # noqa: E402

st.set_page_config(page_title="dataBank CI -- Administration", page_icon="🏦", layout="wide")
injecter_css_global()
logo_sidebar()
selecteur_langue()

titre_page(t("admin.title"), t("admin.subtitle"))

# ------------------------------------------------------------------
# Authentification -- jamais de stacktrace, jamais de message technique
# Authentication -- never a stacktrace, never a technical message
# ------------------------------------------------------------------
if "admin_authentifie" not in st.session_state:
    st.session_state["admin_authentifie"] = False

if not st.session_state["admin_authentifie"]:
    mot_de_passe = st.text_input(t("admin.password_label"), type="password", key="mot_de_passe_admin")
    if mot_de_passe:
        if mot_de_passe == ADMIN_PASSWORD:
            st.session_state["admin_authentifie"] = True
            st.rerun()
        else:
            st.error(t("admin.password_error"))
    st.stop()


def _afficher_etat(zone):
    with zone.container():
        st.subheader(t("admin.state_title"))
        etat = charger_etat_pipeline()
        if etat is None:
            st.info(t("home.pipeline_status_unknown"))
        else:
            statut_pipeline(etat)


def _afficher_logs(zone, chemin_log, offset_initial):
    with zone.container():
        st.subheader(t("admin.logs_title"))
        if not chemin_log.exists():
            st.caption("...")
            return
        with open(chemin_log, encoding="utf-8") as f:
            f.seek(offset_initial)
            contenu = f.read()
        st.code(contenu or "...", language="text")


# ------------------------------------------------------------------
# Section 1 : Statut systeme
# ------------------------------------------------------------------
st.header(t("admin.section1_title"))
etat_actuel = charger_etat_pipeline()
if etat_actuel is None:
    st.info(t("home.pipeline_status_unknown"))
else:
    statut_pipeline(etat_actuel)

st.divider()

# ------------------------------------------------------------------
# Section 2 : Mise a jour des donnees (upload + validation + lancement)
# ------------------------------------------------------------------
st.header(t("admin.section2_title"))

st.subheader(t("admin.current_dataset"))
chemin_actuel = RAW_DIR / XLSX_FILENAME
if chemin_actuel.exists():
    taille_ko = chemin_actuel.stat().st_size / 1024
    st.write(t("admin.dataset_info", chemin=chemin_actuel, taille=f"{taille_ko:.0f}"))
else:
    st.warning(t("common.no_data"))

fichier = st.file_uploader(t("admin.upload_label"), type=["xlsx"])
if fichier is not None:
    try:
        valider_fichier_candidat(fichier)
        st.success(f"{t('admin.validate_button')} : OK")
        st.warning(t("admin.replace_confirm"))
        if st.button(t("admin.upload_button")):
            remplacer_dataset(fichier)
            st.success(t("admin.upload_success"))
    except ValueError as exc:
        # Message de validation metier (feuilles manquantes, fichier illisible...),
        # jamais une stacktrace -- voir src/upload.py::valider_fichier_candidat.
        # Business validation message (missing sheets, unreadable file...),
        # never a stacktrace -- see src/upload.py::valider_fichier_candidat.
        st.error(str(exc))

if st.button(t("admin.run_button"), type="primary"):
    log_path = LOGS_DIR / f"pipeline_{date.today().isoformat()}.log"
    offset_initial = log_path.stat().st_size if log_path.exists() else 0

    processus = subprocess.Popen([sys.executable, "-m", "pipelines.run_pipeline"], cwd=BASE_DIR)

    zone_etat = st.empty()
    zone_logs = st.empty()

    with st.spinner(t("admin.running")):
        while processus.poll() is None:
            _afficher_etat(zone_etat)
            _afficher_logs(zone_logs, log_path, offset_initial)
            time.sleep(2)

    _afficher_etat(zone_etat)
    _afficher_logs(zone_logs, log_path, offset_initial)

st.divider()

# ------------------------------------------------------------------
# Section 3 : Modele IA
# ------------------------------------------------------------------
st.header(t("admin.section3_title"))
mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
champion_version, auc_champion = champion_actuel()

if champion_version is None:
    st.info(t("ml.no_champion"))
else:
    try:
        debut_ms = mlflow.get_run(champion_version.run_id).info.start_time
        date_entrainement = datetime.fromtimestamp(debut_ms / 1000).isoformat(timespec="seconds")
        historique = mlflow.search_runs(experiment_names=[MLFLOW_EXPERIMENT])
    except Exception:
        st.error(t("common.data_error"))
        st.stop()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t("ml.champion_version"), champion_version.version)
    col2.metric(t("ml.champion_auc"), f"{auc_champion:.4f}" if auc_champion is not None else "N/A")
    col3.metric(t("admin.col_status"), champion_version.current_stage)
    col4.metric(t("admin.col_trained_on"), formatter_date(date_entrainement))

    colonnes = [c for c in ["run_id", "start_time", "metrics.auc"] if c in historique.columns]
    st.dataframe(nettoyer_colonnes(historique[colonnes]), use_container_width=True, hide_index=True)

st.divider()

# ------------------------------------------------------------------
# Section 4 : Journal systeme (50 dernieres lignes)
# ------------------------------------------------------------------
st.header(t("admin.section4_title"))
log_du_jour = LOGS_DIR / f"pipeline_{date.today().isoformat()}.log"
if log_du_jour.exists():
    with open(log_du_jour, encoding="utf-8") as f:
        lignes = f.readlines()
    st.code("".join(lignes[-50:]) or "...", language="text")
else:
    st.caption(t("admin.no_logs_today"))

signature_footer()
