"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Lignage des donnees : trace source (feuille xlsx) -> cible (Bronze CSV/Parquet)
pour chaque table ingeree, avec compteur de lignes et colonnes.
"""

import json
from datetime import datetime

from config import BRONZE_DIR, XLSX_FILENAME

LINEAGE_FILE = BRONZE_DIR / "lineage.json"


def build_lineage_entry(table, target_csv, target_parquet, dataframe):
    # Construit une entree de lignage pour une table ingeree
    # Builds a lineage entry for one ingested table
    return {
        "table": table,
        "source": f"xlsx:{XLSX_FILENAME}#{table}",
        "target_csv": str(target_csv),
        "target_parquet": str(target_parquet),
        "rows": int(len(dataframe)),
        "columns": list(dataframe.columns),
    }


def write_lineage(entries, path=None):
    # Ecrit le fichier de lignage JSON complet (une entree par table)
    # Writes the full JSON lineage file (one entry per table)
    path = path or LINEAGE_FILE
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_file": XLSX_FILENAME,
        "tables": entries,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def read_lineage(path=None):
    # Relit le fichier de lignage JSON (utilise par l'admin/dashboard)
    # Reads the JSON lineage file back (used by the admin page/dashboard)
    path = path or LINEAGE_FILE
    with open(path, encoding="utf-8") as f:
        return json.load(f)
