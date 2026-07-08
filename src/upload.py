"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Gestion de l'upload admin : valide un fichier xlsx candidat (feuilles
attendues presentes) avant de remplacer le dataset actif dans data/raw/.
"""

import shutil

import pandas as pd

from config import RAW_DIR, TABLES_ATTENDUES, XLSX_FILENAME
from src.logger import log_event, setup_logger

logger = setup_logger("upload", "api")


class FichierInvalide(Exception):
    """Leve quand le fichier uploade ne respecte pas le contrat de donnees."""


def valider_fichier_candidat(fichier):
    """
    Verifie que les 10 feuilles attendues sont presentes.
    `fichier` : chemin (str/Path) ou objet file-like (ex: UploadedFile Streamlit).
    """
    if hasattr(fichier, "seek"):
        fichier.seek(0)
    try:
        classeur = pd.ExcelFile(fichier)
    except Exception as exc:
        raise FichierInvalide(f"Fichier illisible : {exc}") from exc

    manquantes = [t for t in TABLES_ATTENDUES if t not in classeur.sheet_names]
    if manquantes:
        raise FichierInvalide(f"Feuilles manquantes : {manquantes}")
    return True


def remplacer_dataset(fichier):
    """
    Valide puis remplace data/raw/{XLSX_FILENAME} par le fichier candidat.
    Retourne le chemin final. Leve FichierInvalide si le contrat n'est pas respecte.
    """
    valider_fichier_candidat(fichier)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    destination = RAW_DIR / XLSX_FILENAME

    if hasattr(fichier, "getvalue"):
        with open(destination, "wb") as f:
            f.write(fichier.getvalue())
    else:
        shutil.copyfile(fichier, destination)

    log_event(logger, "INFO", "API", "UPLOAD", "dataset remplace", {"destination": str(destination)})
    return destination
