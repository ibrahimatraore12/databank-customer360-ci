"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Page Admin : upload d'un nouveau dataset, lancement du pipeline et suivi
en temps reel (logs + pipeline_state.json rafraichis toutes les 2 secondes).
"""

import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
for _p in (_DASHBOARD_DIR, _DASHBOARD_DIR.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from config import BASE_DIR, LOGS_DIR, RAW_DIR, XLSX_FILENAME  # noqa: E402
from components.ui import charger_etat_pipeline, selecteur_langue, signature_footer, t  # noqa: E402
from src.upload import FichierInvalide, remplacer_dataset, valider_fichier_candidat  # noqa: E402

st.set_page_config(page_title="dataBank CI -- Admin", page_icon="🏦", layout="wide")
selecteur_langue()

st.title(t("admin.title"))
st.caption(t("admin.subtitle"))


def _afficher_etat(zone):
    with zone.container():
        st.subheader(t("admin.state_title"))
        etat = charger_etat_pipeline()
        if etat is None:
            st.info(t("home.pipeline_status_unknown"))
        else:
            st.json(etat, expanded=False)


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


# --- Dataset actuel ---
st.subheader(t("admin.current_dataset"))
chemin_actuel = RAW_DIR / XLSX_FILENAME
if chemin_actuel.exists():
    taille_ko = chemin_actuel.stat().st_size / 1024
    st.write(f"`{chemin_actuel}` -- {taille_ko:.0f} Ko")
else:
    st.warning(t("common.no_data"))

st.divider()

# --- Upload et remplacement ---
fichier = st.file_uploader(t("admin.upload_label"), type=["xlsx"])

if fichier is not None:
    try:
        valider_fichier_candidat(fichier)
        st.success(f"{t('admin.validate_button')} : OK")
        st.warning(t("admin.replace_confirm"))
        if st.button(t("admin.upload_button")):
            destination = remplacer_dataset(fichier)
            st.success(f"{destination}")
    except FichierInvalide as exc:
        st.error(str(exc))

st.divider()

# --- Lancement du pipeline + suivi temps reel ---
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

    code_retour = processus.returncode
    if code_retour == 0:
        st.success(f"Pipeline termine : SUCCESS (code {code_retour})")
    elif code_retour == 2:
        st.warning(f"Pipeline termine : PARTIAL (code {code_retour})")
    else:
        st.error(f"Pipeline termine : FAILURE (code {code_retour})")

signature_footer()
