"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Tests unitaires src/ingest.py -- utilisent des xlsx synthetiques (pas le
dataset reel, jamais present en CI puisque data/ est gitignore).
"""

import pandas as pd
import pytest

from config import TABLES_ATTENDUES
from src.ingest import ingest_xlsx


def _ecrire_xlsx_synthetique(chemin, tables):
    with pd.ExcelWriter(chemin) as writer:
        for nom, df in tables.items():
            df.to_excel(writer, sheet_name=nom, index=False)


def _tables_completes():
    return {
        table: pd.DataFrame({"customer_id": ["C0001", "C0002"], "valeur": [1, 2]})
        for table in TABLES_ATTENDUES
    }


def test_ingest_xlsx_absent(tmp_path):
    chemin_absent = tmp_path / "does_not_exist.xlsx"
    with pytest.raises(FileNotFoundError):
        ingest_xlsx(chemin_absent)


def test_ingest_xlsx_feuille_manquante(tmp_path):
    tables = _tables_completes()
    del tables["Loans"]  # une feuille attendue manque
    chemin = tmp_path / "incomplet.xlsx"
    _ecrire_xlsx_synthetique(chemin, tables)

    with pytest.raises(ValueError, match="Loans"):
        ingest_xlsx(chemin)


def test_ingest_xlsx_succes(tmp_path, monkeypatch):
    bronze_dir = tmp_path / "bronze"
    # BASE_DIR doit englober BRONZE_DIR : ingest.py rend les chemins de
    # lignage relatifs a BASE_DIR pour rester portables entre environnements.
    monkeypatch.setattr("src.ingest.BASE_DIR", tmp_path)
    monkeypatch.setattr("src.ingest.BRONZE_DIR", bronze_dir)
    monkeypatch.setattr("src.lineage.LINEAGE_FILE", bronze_dir / "lineage.json")

    chemin = tmp_path / "complet.xlsx"
    _ecrire_xlsx_synthetique(chemin, _tables_completes())

    tables = ingest_xlsx(chemin)

    assert set(tables.keys()) == set(TABLES_ATTENDUES)
    assert len(tables["Customers"]) == 2
    assert (bronze_dir / "customers.csv").exists()
    assert (bronze_dir / "customers.parquet").exists()
    assert (bronze_dir / "lineage.json").exists()
