"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Orchestration complete du pipeline : Bronze -> Silver -> Gold -> ML.
Ecrit l'etat en temps reel dans logs/pipeline_state.json (un dict simple,
pas de classe -- voir creer_etat()/ecrire_etat() ci-dessous).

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
from pipelines.run_ml_pipeline import main as entrainer_et_scorer_modele_ml
from src.ingest import ingest_xlsx
from src.logger import log_event, setup_logger, tracer
from src.validation import valider_bronze, valider_customer_360, valider_dbt_run, valider_dbt_test

logger = setup_logger("run_pipeline", "pipeline")

ETAPES = ["BRONZE", "SILVER", "GOLD", "ML"]


# ------------------------------------------------------------------
# Etat du pipeline (dict simple, persiste dans pipeline_state.json)
# Pipeline state (plain dict, persisted to pipeline_state.json)
# ------------------------------------------------------------------
def creer_etat(dataset_utilise):
    # Cree l'etat initial et l'ecrit immediatement sur disque
    # Creates the initial state and writes it to disk right away
    etat = {
        "run_id": str(uuid.uuid4()),
        "statut": "EN_COURS",
        "etape_courante": None,
        "debut": datetime.now().isoformat(timespec="seconds"),
        "fin": None,
        "duree_s": None,
        "dataset_utilise": dataset_utilise,
        "etapes": {nom: {"statut": "EN_ATTENTE"} for nom in ETAPES},
        "erreurs": [],
        "avertissements": [],
    }
    ecrire_etat(etat)
    return etat


def ecrire_etat(etat):
    # Ecrit l'etat courant dans logs/pipeline_state.json (ecriture atomique)
    # Writes the current state to logs/pipeline_state.json (atomic write)
    PIPELINE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PIPELINE_STATE_FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(etat, f, ensure_ascii=False, indent=2, default=str)
    tmp.replace(PIPELINE_STATE_FILE)


def demarrer_etape(etat, nom):
    # Marque une etape comme demarree et sauvegarde l'etat
    # Marks a step as started and saves the state
    etat["etape_courante"] = nom
    etat["etapes"][nom] = {
        "statut": "EN_COURS",
        "debut": datetime.now().isoformat(timespec="seconds"),
    }
    ecrire_etat(etat)


def terminer_etape(etat, nom, details=None):
    # Marque une etape comme terminee avec sa duree, et sauvegarde
    # Marks a step as completed with its duration, and saves
    etape = etat["etapes"][nom]
    fin = datetime.now()
    etape["statut"] = "OK"
    etape["fin"] = fin.isoformat(timespec="seconds")
    etape["duree_s"] = round((fin - datetime.fromisoformat(etape["debut"])).total_seconds(), 2)
    if details:
        etape["details"] = details
    ecrire_etat(etat)


def echouer_etape(etat, nom, message):
    # Marque une etape comme en echec et enregistre l'erreur
    # Marks a step as failed and records the error
    etat["etapes"][nom]["statut"] = "ECHEC"
    etat["etapes"][nom]["erreur"] = message
    etat["erreurs"].append({"etape": nom, "message": message})
    ecrire_etat(etat)


def marquer_partiel(etat, nom, message):
    # Marque une etape comme partielle (non bloquante) et ajoute un avertissement
    # Marks a step as partial (non-blocking) and adds a warning
    etat["etapes"][nom]["statut"] = "PARTIAL"
    etat["avertissements"].append({"etape": nom, "message": message})
    ecrire_etat(etat)


def ajouter_avertissements(etat, avertissements):
    # Ajoute une liste d'avertissements a l'etat et sauvegarde
    # Adds a list of warnings to the state and saves
    etat["avertissements"].extend(avertissements)
    ecrire_etat(etat)


def finaliser_etat(etat, statut):
    # Fixe le statut final, la date de fin et la duree totale
    # Sets the final status, end time and total duration
    fin = datetime.now()
    etat["statut"] = statut
    etat["fin"] = fin.isoformat(timespec="seconds")
    etat["duree_s"] = round((fin - datetime.fromisoformat(etat["debut"])).total_seconds(), 2)
    ecrire_etat(etat)


# ------------------------------------------------------------------
# dbt (Silver / Gold)
# ------------------------------------------------------------------
def _dbt_env():
    # Environnement passe a dbt : profils + BRONZE_DIR absolu (independant du CWD)
    # Environment passed to dbt: profiles + absolute BRONZE_DIR (CWD-independent)
    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(DBT_PROJECT_DIR)
    env["BRONZE_DIR"] = str(BRONZE_DIR)
    return env


def _dbt_run(selecteur, couche):
    # Lance `dbt run --select <selecteur>` et remonte un ValueError si ca echoue
    # Runs `dbt run --select <selecteur>` and raises ValueError on failure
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
    # Compte les tests dbt en echec depuis target/run_results.json
    # Counts failed dbt tests from target/run_results.json
    chemin = DBT_PROJECT_DIR / "target" / "run_results.json"
    if not chemin.exists():
        return 0
    with open(chemin, encoding="utf-8") as f:
        data = json.load(f)
    return sum(1 for r in data.get("results", []) if r.get("status") in ("fail", "error"))


def _dbt_test():
    # Lance `dbt test` et remonte un ValueError si un test echoue
    # Runs `dbt test` and raises ValueError if any test fails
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
    # Compte les lignes du mart Gold customer_360
    # Counts the rows in the customer_360 Gold mart
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        return con.execute("select count(*) from main_marts.customer_360").fetchone()[0]
    finally:
        con.close()


# ------------------------------------------------------------------
# Orchestration
# ------------------------------------------------------------------
@tracer("ORCHESTRATION", "PIPELINE", logger)
def run_pipeline():
    # Enchaine Bronze -> Silver -> Gold -> ML, ecrit l'etat a chaque etape
    # Chains Bronze -> Silver -> Gold -> ML, writes the state at every step
    etat = creer_etat(dataset_utilise=XLSX_FILENAME)

    # --- BRONZE : ingestion + validation (bloquant) ---
    # --- BRONZE: ingestion + validation (blocking) ---
    try:
        demarrer_etape(etat, "BRONZE")
        tables = ingest_xlsx()
        avertissements = valider_bronze(tables)
        ajouter_avertissements(etat, avertissements)
        terminer_etape(etat, "BRONZE", {"tables": len(tables)})
    except (FileNotFoundError, ValueError) as exc:
        echouer_etape(etat, "BRONZE", str(exc))
        finaliser_etat(etat, "FAILURE")
        log_event(
            logger, "ERROR", "ORCHESTRATION", "BRONZE", "etape bloquante en echec", {"erreur": str(exc)},
        )
        return EXIT_FAILURE

    # --- SILVER : dbt run staging + intermediate (bloquant) ---
    # --- SILVER: dbt run staging + intermediate (blocking) ---
    try:
        demarrer_etape(etat, "SILVER")
        _dbt_run("staging.*", "SILVER")
        _dbt_run("intermediate.*", "SILVER")
        terminer_etape(etat, "SILVER")
    except ValueError as exc:
        echouer_etape(etat, "SILVER", str(exc))
        finaliser_etat(etat, "FAILURE")
        log_event(
            logger, "ERROR", "ORCHESTRATION", "SILVER", "etape bloquante en echec", {"erreur": str(exc)},
        )
        return EXIT_FAILURE

    # --- GOLD : dbt run marts + dbt test + volumetrie customer_360 (bloquant) ---
    # --- GOLD: dbt run marts + dbt test + customer_360 row count (blocking) ---
    try:
        demarrer_etape(etat, "GOLD")
        _dbt_run("marts.*", "GOLD")
        _dbt_test()
        nb_lignes = _compter_customer_360()
        valider_customer_360(nb_lignes)
        terminer_etape(etat, "GOLD", {"customer_360_lignes": nb_lignes})
    except ValueError as exc:
        echouer_etape(etat, "GOLD", str(exc))
        finaliser_etat(etat, "FAILURE")
        log_event(logger, "ERROR", "ORCHESTRATION", "GOLD", "etape bloquante en echec", {"erreur": str(exc)})
        return EXIT_FAILURE

    # --- ML : non bloquant -> PARTIAL si echec, dashboard reste disponible ---
    # --- ML: non-blocking -> PARTIAL on failure, dashboard stays available ---
    demarrer_etape(etat, "ML")
    try:
        resultat_ml = entrainer_et_scorer_modele_ml()
        terminer_etape(
            etat, "ML",
            {
                "auc": round(resultat_ml["auc"], 4),
                "n_test": resultat_ml["n_test"],
                "n_scores": resultat_ml["n_scores"],
            },
        )
        finaliser_etat(etat, "SUCCESS")
        log_event(logger, "INFO", "ORCHESTRATION", "PIPELINE", "pipeline termine : SUCCESS", {})
        return EXIT_SUCCESS
    except Exception as exc:
        marquer_partiel(etat, "ML", str(exc))
        finaliser_etat(etat, "PARTIAL")
        log_event(
            logger, "WARNING", "ORCHESTRATION", "ML", "ML echoue -- pipeline PARTIAL", {"erreur": str(exc)},
        )
        return EXIT_PARTIAL


if __name__ == "__main__":
    sys.exit(run_pipeline())
