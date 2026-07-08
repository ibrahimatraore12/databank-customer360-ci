"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Ingestion Bronze : lit les 10 feuilles du xlsx source et ecrit chaque table
en CSV + Parquet dans data/bronze/, avec lignage JSON associe.
"""

import pandas as pd

from config import BASE_DIR, BRONZE_DIR, RAW_DIR, TABLES_ATTENDUES, XLSX_FILENAME
from src.lineage import build_lineage_entry, write_lineage
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("ingest", "pipeline")


def _chemin_xlsx():
    return RAW_DIR / XLSX_FILENAME


def _nom_fichier_bronze(table):
    return table.lower()


@tracer("BRONZE", "INGEST", logger)
def ingest_xlsx(xlsx_path=None):
    """
    Lit chaque feuille attendue du xlsx source et ecrit data/bronze/{table}.csv
    et data/bronze/{table}.parquet. Ecrit aussi le lignage JSON.

    Leve FileNotFoundError si le xlsx est absent (erreur bloquante).
    Leve ValueError si une feuille attendue manque (erreur bloquante).

    Retourne un dict {table: DataFrame}.
    """
    xlsx_path = xlsx_path or _chemin_xlsx()

    if not xlsx_path.exists():
        log_event(
            logger, "ERROR", "BRONZE", "INGEST",
            "fichier xlsx absent", {"chemin": str(xlsx_path)},
        )
        raise FileNotFoundError(f"Fichier xlsx introuvable : {xlsx_path}")

    classeur = pd.ExcelFile(xlsx_path)
    feuilles_absentes = [t for t in TABLES_ATTENDUES if t not in classeur.sheet_names]
    if feuilles_absentes:
        log_event(
            logger, "ERROR", "BRONZE", "INGEST",
            "feuilles manquantes dans le xlsx", {"feuilles": feuilles_absentes},
        )
        raise ValueError(f"Feuilles manquantes dans le xlsx : {feuilles_absentes}")

    BRONZE_DIR.mkdir(parents=True, exist_ok=True)

    tables = {}
    entries = []
    for table in TABLES_ATTENDUES:
        df = classeur.parse(table)
        tables[table] = df

        nom = _nom_fichier_bronze(table)
        chemin_csv = BRONZE_DIR / f"{nom}.csv"
        chemin_parquet = BRONZE_DIR / f"{nom}.parquet"
        df.to_csv(chemin_csv, index=False)
        df.to_parquet(chemin_parquet, index=False)

        entries.append(build_lineage_entry(
            table,
            chemin_csv.relative_to(BASE_DIR),
            chemin_parquet.relative_to(BASE_DIR),
            df,
        ))
        log_event(
            logger, "DEBUG", "BRONZE", "INGEST",
            f"table {table} ecrite", {"lignes": len(df), "colonnes": len(df.columns)},
        )

    write_lineage(entries)
    log_event(
        logger, "INFO", "BRONZE", "INGEST", "ingestion terminee",
        {"tables": len(tables), "total_lignes": sum(len(df) for df in tables.values())},
    )
    return tables


if __name__ == "__main__":
    ingest_xlsx()
