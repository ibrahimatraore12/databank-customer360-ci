"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Architecture de logging a 4 flux :
  logs/pipeline_YYYY-MM-DD.log  : Bronze, Silver, Gold, orchestration (DEBUG+)
  logs/ml_YYYY-MM-DD.log        : Entrainement, drift, predictions (DEBUG+)
  logs/api_YYYY-MM-DD.log       : Acces Streamlit, uploads admin (INFO+)
  logs/errors_YYYY-MM-DD.log    : Tous les ERROR/CRITICAL de tous les flux
"""

import functools
import json
import logging
import time
from datetime import date
from logging.handlers import RotatingFileHandler

from config import LOGS_DIR

FLUX_NIVEAUX = {
    "pipeline": logging.DEBUG,
    "ml": logging.DEBUG,
    "api": logging.INFO,
}

MAX_BYTES = 10 * 1024 * 1024  # 10 Mo
BACKUP_COUNT = 5

_FORMATTER = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# Registre des loggers deja configures : evite la duplication de handlers
# lorsque setup_logger est appele plusieurs fois pour le meme (nom, flux).
_LOGGERS = {}


def _make_file_handler(chemin, niveau):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        chemin, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    handler.setLevel(niveau)
    handler.setFormatter(_FORMATTER)
    return handler


def setup_logger(nom, flux):
    """
    Retourne un logger singleton nomme `nom`, ecrivant dans logs/{flux}_{date}.log
    et repercutant tout ERROR/CRITICAL dans logs/errors_{date}.log.

    flux : "pipeline" | "ml" | "api"
    """
    if flux not in FLUX_NIVEAUX:
        raise ValueError(f"flux inconnu : {flux!r} (attendu : {list(FLUX_NIVEAUX)})")

    cle = (nom, flux)
    if cle in _LOGGERS:
        return _LOGGERS[cle]

    today = date.today().isoformat()
    niveau_flux = FLUX_NIVEAUX[flux]

    logger = logging.getLogger(f"databank.{flux}.{nom}")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if not logger.handlers:
        logger.addHandler(_make_file_handler(LOGS_DIR / f"{flux}_{today}.log", niveau_flux))

        erreurs_handler = _make_file_handler(LOGS_DIR / f"errors_{today}.log", logging.ERROR)
        logger.addHandler(erreurs_handler)

    _LOGGERS[cle] = logger
    return logger


def log_event(logger, niveau, couche, etape, message, contexte=None):
    """
    Log structure : "[COUCHE][ETAPE] | MESSAGE | {contexte_json}"

    niveau : "DEBUG" | "INFO" | "WARNING" | "ERROR" | "CRITICAL"
    contexte : dict optionnel serialise en JSON compact
    """
    entete = f"[{couche.upper()}][{etape.upper()}]".ljust(24)
    contenu = f"{entete} | {message}"
    if contexte:
        contenu += f" | {json.dumps(contexte, ensure_ascii=False, default=str)}"

    niveau_num = getattr(logging, niveau.upper(), logging.INFO)
    logger.log(niveau_num, contenu)


def tracer(couche, etape, logger):
    """
    Decorateur : log automatiquement le debut, la fin (avec duree) et les
    erreurs eventuelles d'une fonction, sous la forme des logs structures.
    """

    def decorateur(fonction):
        @functools.wraps(fonction)
        def wrapper(*args, **kwargs):
            log_event(logger, "DEBUG", couche, etape, "DEBUT")
            debut = time.perf_counter()
            try:
                resultat = fonction(*args, **kwargs)
            except Exception as exc:
                duree_s = round(time.perf_counter() - debut, 3)
                log_event(
                    logger, "ERROR", couche, etape, "ECHEC",
                    {"duree_s": duree_s, "erreur": str(exc)},
                )
                raise
            duree_s = round(time.perf_counter() - debut, 3)
            log_event(logger, "INFO", couche, etape, "OK", {"duree_s": duree_s})
            return resultat

        return wrapper

    return decorateur
