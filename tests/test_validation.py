"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Tests unitaires src/validation.py -- bloquant vs non-bloquant, sur des
tables synthetiques (pas le dataset reel).
"""

import pandas as pd
import pytest

from src.validation import (
    ErreurBloquante,
    valider_bronze,
    valider_cles_critiques,
    valider_customer_360,
    valider_dbt_run,
    valider_dbt_test,
    valider_volumetrie,
)


def _tables_valides():
    return {
        "Customers": pd.DataFrame({"customer_id": ["C0001", "C0002", "C0003"]}),
        "Accounts": pd.DataFrame({"account_id": ["A1", "A2"], "customer_id": ["C0001", "C0002"]}),
        "Transactions": pd.DataFrame({
            "txn_id": ["T1", "T2"], "account_id": ["A1", "A2"], "customer_id": ["C0001", "C0002"],
        }),
        "Loans": pd.DataFrame({"loan_id": ["L1"], "customer_id": ["C0001"]}),
        "Cards": pd.DataFrame({"card_id": ["K1"], "customer_id": ["C0001"]}),
        "Branches": pd.DataFrame({"branch_id": ["B1"]}),
        "Channels": pd.DataFrame({"channel_id": ["CH01"]}),
        "Interactions": pd.DataFrame({"interaction_id": ["I1"], "customer_id": ["C0001"]}),
        "Complaints": pd.DataFrame({"complaint_id": ["R1"], "customer_id": ["C0001"]}),
        "Offers": pd.DataFrame({"offer_id": ["O1"], "customer_id": ["C0001"]}),
    }


def test_valider_cles_critiques_ok():
    valider_cles_critiques(_tables_valides())  # ne doit pas lever


def test_valider_cles_critiques_customer_id_null():
    tables = _tables_valides()
    tables["Customers"].loc[0, "customer_id"] = None
    with pytest.raises(ErreurBloquante, match="Customers.customer_id"):
        valider_cles_critiques(tables)


def test_valider_volumetrie_ecart_non_bloquant():
    avertissements = valider_volumetrie(_tables_valides())
    assert any(a["type"] == "volumetrie" for a in avertissements)


def test_valider_bronze_bout_en_bout():
    avertissements = valider_bronze(_tables_valides())
    assert isinstance(avertissements, list)


def test_valider_customer_360_ok():
    valider_customer_360(140)  # ne doit pas lever


def test_valider_customer_360_ecart_bloquant():
    with pytest.raises(ErreurBloquante):
        valider_customer_360(139)


def test_valider_dbt_run_echec():
    with pytest.raises(ErreurBloquante):
        valider_dbt_run(False, "boom")


def test_valider_dbt_test_echecs():
    with pytest.raises(ErreurBloquante):
        valider_dbt_test(2, "2 tests failed")
    valider_dbt_test(0)  # ne doit pas lever
