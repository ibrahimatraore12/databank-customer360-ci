"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Orchestration COUCHE 1 + COUCHE 2 : applique les MEMES fonctions
d'enrichissement (Mobile Money, Credit Bureau, NBI) aux 140 clients reels
ET aux 400 clients synthetiques, puis combine les deux populations dans
des fichiers uniques consommes par dbt.

# POURQUOI UN SCRIPT D'ORCHESTRATION SEPARE :
# src/data_enrichment.py (Etape 0a-0c) et src/synthetic_data_generator.py
# (Etape 0d) exposent des fonctions REUTILISABLES, testees independamment
# feature par feature dans cet ordre precis. Ce module les appelle dans le
# bon ordre et les COMBINE -- sans dupliquer leur logique.
#
# POURQUOI REAPPLIQUER mobile_money/credit_bureau/NBI SUR LE SYNTHETIQUE :
# Sans ca, mobile_money_provider/bureau_score/nbi_estime_xof seraient NULL
# pour 400 des 540 lignes de customer_360 (74%) -- inutilisable en ML.
# Les fonctions generate_mobile_money_data/generate_credit_bureau_data/
# generate_profitability_data sont GENERIQUES : elles ne demandent que des
# colonnes presentes aussi bien chez les 140 reels que chez les 400
# synthetiques (customer_id, segment, risk_band, mobile_money_linked,
# comptes/transactions/cartes/prets) -- les reappliquer au synthetique
# est donc la MEME logique, pas une seconde implementation (principe
# Semantic Layer, deja applique a Etape 0d pour score_digital).
#
# CONSEQUENCE IMPORTANTE : les fichiers mobile_money_enriched.csv,
# credit_bureau_enriched.csv et customer_profitability.csv produits ici
# ECRASENT les versions "140 lignes seulement" de l'Etape 0a-0c avec des
# versions "540 lignes" (reel + synthetique, marquees is_synthetic). C'est
# volontaire : dbt ne doit lire qu'UNE version de chaque fichier.
"""

import pandas as pd

from config import BRONZE_DIR, ENRICHED_DIR
from src.data_enrichment import (
    generate_credit_bureau_data,
    generate_mobile_money_data,
    generate_profitability_data,
)
from src.logger import log_event, setup_logger, tracer
from src.synthetic_data_generator import generate_synthetic_customers

logger = setup_logger("build_enriched_layer", "pipeline")

SEED = 42


@tracer("ENRICHMENT", "BUILD_ENRICHED_LAYER", logger)
def construire_couche_enrichie() -> dict:
    """
    Execute le pipeline d'enrichissement complet et ecrit les fichiers
    finaux dans data/enriched/. Retourne un dict de DataFrames pour
    inspection/tests (mobile_money, credit_bureau, profitability,
    synthetic_sheets).
    """
    ENRICHED_DIR.mkdir(parents=True, exist_ok=True)

    # --- Population reelle (140) ---
    df_real = pd.read_csv(BRONZE_DIR / "customers.csv")
    df_real_accounts = pd.read_csv(BRONZE_DIR / "accounts.csv")
    df_real_transactions = pd.read_csv(BRONZE_DIR / "transactions.csv")
    df_real_cards = pd.read_csv(BRONZE_DIR / "cards.csv")
    df_real_loans = pd.read_csv(BRONZE_DIR / "loans.csv")

    mm_reel = generate_mobile_money_data(df_real, seed=SEED)
    bureau_reel = generate_credit_bureau_data(df_real, seed=SEED)
    profit_reel = generate_profitability_data(
        df_real, df_real_accounts, df_real_transactions, df_real_cards, df_real_loans, seed=SEED
    )
    for df in (mm_reel, bureau_reel, profit_reel):
        df["is_synthetic"] = False

    # --- Population synthetique (400) ---
    sheets = generate_synthetic_customers(df_real, n_synthetic=400, churn_rate_target=0.10, seed=SEED)
    df_synth = sheets["Customers"]

    mm_synth = generate_mobile_money_data(df_synth, seed=SEED)
    bureau_synth = generate_credit_bureau_data(df_synth, seed=SEED)
    profit_synth = generate_profitability_data(
        df_synth, sheets["Accounts"], sheets["Transactions"], sheets["Cards"], sheets["Loans"], seed=SEED
    )
    for df in (mm_synth, bureau_synth, profit_synth):
        df["is_synthetic"] = True

    mm_total = pd.concat([mm_reel, mm_synth], ignore_index=True)
    bureau_total = pd.concat([bureau_reel, bureau_synth], ignore_index=True)
    profit_total = pd.concat([profit_reel, profit_synth], ignore_index=True)

    mm_total.to_csv(ENRICHED_DIR / "mobile_money_enriched.csv", index=False)
    bureau_total.to_csv(ENRICHED_DIR / "credit_bureau_enriched.csv", index=False)
    profit_total.to_csv(ENRICHED_DIR / "customer_profitability.csv", index=False)

    # Feuille Customers a plat (dbt ne lit pas le xlsx multi-feuilles
    # directement -- voir stg_synthetic_customers.sql) + xlsx complet (audit)
    df_synth.to_csv(ENRICHED_DIR / "synthetic_customers.csv", index=False)
    with pd.ExcelWriter(ENRICHED_DIR / "synthetic_customers_400.xlsx", engine="openpyxl") as writer:
        for nom_feuille, df in sheets.items():
            df.to_excel(writer, sheet_name=nom_feuille, index=False)

    log_event(
        logger, "INFO", "ENRICHMENT", "BUILD_ENRICHED_LAYER",
        "couche enrichie complete construite",
        {
            "n_mobile_money": len(mm_total), "n_credit_bureau": len(bureau_total),
            "n_profitability": len(profit_total), "n_synthetic_customers": len(df_synth),
        },
    )

    return {
        "mobile_money": mm_total,
        "credit_bureau": bureau_total,
        "profitability": profit_total,
        "synthetic_sheets": sheets,
    }


if __name__ == "__main__":
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 160)

    resultats = construire_couche_enrichie()

    print("\n--- Fichiers finaux (140 reels + 400 synthetiques = 540) ---")
    for nom in ["mobile_money", "credit_bureau", "profitability"]:
        df = resultats[nom]
        print(f"{nom:15s} : {df.shape} -- is_synthetic : {df['is_synthetic'].value_counts().to_dict()}")

    print("\n--- Coherence NBI (reel vs synthetique, par segment) ---")
    profit = resultats["profitability"]
    print(profit.groupby(["segment", "is_synthetic"])["nbi_estime_xof"].mean().round(0))
