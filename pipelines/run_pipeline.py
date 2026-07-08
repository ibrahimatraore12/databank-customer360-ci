"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Orchestration complete du pipeline : Bronze -> Silver -> Gold -> ML.
Ecrit l'etat en temps reel dans logs/pipeline_state.json (PipelineState).

Codes de retour :
  0 = SUCCESS : toutes les etapes OK
  1 = FAILURE : etape critique echouee (Bronze, Silver, Gold)
  2 = PARTIAL : data OK, ML echoue (dashboard disponible)
"""

import json
import os
import subprocess
import sys
import uuid
from datetime import datetime

import duckdb

from config import (
    BRONZE_DIR,
    DBT_PROJECT_DIR,
    DUCKDB_PATH,
    EXIT_FAILURE,
    EXIT_PARTIAL,
    EXIT_SUCCESS,
    PIPELINE_STATE_FILE,
    XLSX_FILENAME,
)
from pipelines.run_ml_pipeline import run_ml_pipeline
from src.ingest import ingest_xlsx
from src.logger import log_event, setup_logger, tracer
from src.validation import (
    ErreurBloquante,
    valider_bronze,
    valider_customer_360,
    valider_dbt_run,
    valider_dbt_test,
)

logger = setup_logger("run_pipeline", "pipeline")

ETAPES = ["BRONZE", "SILVER", "GOLD", "ML"]


class PipelineState:
    """Etat du pipeline, ecrit en temps reel dans logs/pipeline_state.json."""

    def __init__(self, dataset_utilise):
        self.run_id = str(uuid.uuid4())
        self.debut = datetime.now()
        self.fin = None
        self.statut = "EN_COURS"
        self.etape_courante = None
        self.dataset_utilise = dataset_utilise
        self.etapes = {nom: {"statut": "EN_ATTENTE"} for nom in ETAPES}
        self.erreurs = []
        self.avertissements = []
        self._write()

    def demarrer_etape(self, nom):
        self.etape_courante = nom
        self.etapes[nom] = {
            "statut": "EN_COURS",
            "debut": datetime.now().isoformat(timespec="seconds"),
        }
        self._write()

    def terminer_etape(self, nom, details=None):
        etape = self.etapes[nom]
        fin = datetime.now()
        etape["statut"] = "OK"
        etape["fin"] = fin.isoformat(timespec="seconds")
        etape["duree_s"] = round((fin - datetime.fromisoformat(etape["debut"])).total_seconds(), 2)
        if details:
            etape["details"] = details
        self._write()

    def echouer_etape(self, nom, message):
        self.etapes[nom]["statut"] = "ECHEC"
        self.etapes[nom]["erreur"] = message
        self.erreurs.append({"etape": nom, "message": message})
        self._write()

    def marquer_partiel(self, nom, message):
        self.etapes[nom]["statut"] = "PARTIAL"
        self.avertissements.append({"etape": nom, "message": message})
        self._write()

    def ajouter_avertissements(self, avertissements):
        self.avertissements.extend(avertissements)
        self._write()

    def finaliser(self, statut):
        self.statut = statut
        self.fin = datetime.now()
        self._write()

    def to_dict(self):
        duree_s = round((self.fin - self.debut).total_seconds(), 2) if self.fin else None
        return {
            "run_id": self.run_id,
            "statut": self.statut,
            "etape_courante": self.etape_courante,
            "debut": self.debut.isoformat(timespec="seconds"),
            "fin": self.fin.isoformat(timespec="seconds") if self.fin else None,
            "duree_s": duree_s,
            "dataset_utilise": self.dataset_utilise,
            "etapes": self.etapes,
            "erreurs": self.erreurs,
            "avertissements": self.avertissements,
        }

    def _write(self):
        PIPELINE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PIPELINE_STATE_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2, default=str)
        tmp.replace(PIPELINE_STATE_FILE)


def _dbt_env():
    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(DBT_PROJECT_DIR)
    env["BRONZE_DIR"] = str(BRONZE_DIR)
    return env


def _dbt_run(selecteur, couche):
    resultat = subprocess.run(
        ["dbt", "run", "--select", selecteur],
        cwd=DBT_PROJECT_DIR, env=_dbt_env(), capture_output=True, text=True,
    )
    log_event(
        logger, "DEBUG", couche, "DBT_RUN", f"dbt run --select {selecteur}",
        {"returncode": resultat.returncode},
    )
    if resultat.returncode != 0:
        log_event(logger, "ERROR", couche, "DBT_RUN", "dbt run a echoue", {"stderr": resultat.stderr[-2000:]})
    valider_dbt_run(resultat.returncode == 0, (resultat.stdout + resultat.stderr)[-2000:])


def _lire_nb_echecs_tests():
    chemin = DBT_PROJECT_DIR / "target" / "run_results.json"
    if not chemin.exists():
        return 0
    with open(chemin, encoding="utf-8") as f:
        data = json.load(f)
    return sum(1 for r in data.get("results", []) if r.get("status") in ("fail", "error"))


def _dbt_test():
    resultat = subprocess.run(
        ["dbt", "test"], cwd=DBT_PROJECT_DIR, env=_dbt_env(), capture_output=True, text=True,
    )
    nb_echecs = _lire_nb_echecs_tests()
    log_event(
        logger, "INFO", "GOLD", "DBT_TEST", "dbt test termine",
        {"nb_echecs": nb_echecs, "returncode": resultat.returncode},
    )
    valider_dbt_test(nb_echecs, f"{nb_echecs} test(s) en echec (voir dbt_project/target/run_results.json)")


def _compter_customer_360():
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        return con.execute("select count(*) from main_marts.customer_360").fetchone()[0]
    finally:
        con.close()


@tracer("ORCHESTRATION", "PIPELINE", logger)
def run_pipeline():
    etat = PipelineState(dataset_utilise=XLSX_FILENAME)

    # --- BRONZE : ingestion + validation (bloquant) ---
    try:
        etat.demarrer_etape("BRONZE")
        tables = ingest_xlsx()
        avertissements = valider_bronze(tables)
        etat.ajouter_avertissements(avertissements)
        etat.terminer_etape("BRONZE", {"tables": len(tables)})
    except (FileNotFoundError, ValueError, ErreurBloquante) as exc:
        etat.echouer_etape("BRONZE", str(exc))
        etat.finaliser("FAILURE")
        log_event(
            logger, "ERROR", "ORCHESTRATION", "BRONZE", "etape bloquante en echec", {"erreur": str(exc)},
        )
        return EXIT_FAILURE

    # --- SILVER : dbt run staging + intermediate (bloquant) ---
    try:
        etat.demarrer_etape("SILVER")
        _dbt_run("staging.*", "SILVER")
        _dbt_run("intermediate.*", "SILVER")
        etat.terminer_etape("SILVER")
    except ErreurBloquante as exc:
        etat.echouer_etape("SILVER", str(exc))
        etat.finaliser("FAILURE")
        log_event(
            logger, "ERROR", "ORCHESTRATION", "SILVER", "etape bloquante en echec", {"erreur": str(exc)},
        )
        return EXIT_FAILURE

    # --- GOLD : dbt run marts + dbt test + volumetrie customer_360 (bloquant) ---
    try:
        etat.demarrer_etape("GOLD")
        _dbt_run("marts.*", "GOLD")
        _dbt_test()
        nb_lignes = _compter_customer_360()
        valider_customer_360(nb_lignes)
        etat.terminer_etape("GOLD", {"customer_360_lignes": nb_lignes})
    except ErreurBloquante as exc:
        etat.echouer_etape("GOLD", str(exc))
        etat.finaliser("FAILURE")
        log_event(logger, "ERROR", "ORCHESTRATION", "GOLD", "etape bloquante en echec", {"erreur": str(exc)})
        return EXIT_FAILURE

    # --- ML : non bloquant -> PARTIAL si echec, dashboard reste disponible ---
    etat.demarrer_etape("ML")
    try:
        resultat_ml = run_ml_pipeline()
        etat.ajouter_avertissements(resultat_ml["avertissements"])
        etat.terminer_etape(
            "ML", {"auc": round(resultat_ml["auc_nouveau"], 4), "n_scores": resultat_ml["n_scores"]},
        )
        etat.finaliser("SUCCESS")
        log_event(logger, "INFO", "ORCHESTRATION", "PIPELINE", "pipeline termine : SUCCESS", {})
        return EXIT_SUCCESS
    except Exception as exc:
        etat.marquer_partiel("ML", str(exc))
        etat.finaliser("PARTIAL")
        log_event(
            logger, "WARNING", "ORCHESTRATION", "ML", "ML echoue -- pipeline PARTIAL", {"erreur": str(exc)},
        )
        return EXIT_PARTIAL


if __name__ == "__main__":
    sys.exit(run_pipeline())
