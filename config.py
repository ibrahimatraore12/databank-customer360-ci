"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Configuration centrale : chemins, seuils KPI et parametres MLOps.
Toute constante utilisee par plus d'un module doit vivre ici.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# ------------------------------------------------------------------
# Application (surchargeable via .env, voir .env.example)
# ------------------------------------------------------------------
APP_LANG_DEFAULT = os.getenv("APP_LANG_DEFAULT", "fr")
LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "databank-admin")

# ------------------------------------------------------------------
# Chemins
# ------------------------------------------------------------------
XLSX_FILENAME = "starter_dataset.xlsx"
RAW_DIR = BASE_DIR / "data" / "raw"
BRONZE_DIR = BASE_DIR / "data" / "bronze"
ENRICHED_DIR = BASE_DIR / "data" / "enriched"
DUCKDB_PATH = BASE_DIR / "data" / "databank.duckdb"
LOGS_DIR = BASE_DIR / "logs"
PIPELINE_STATE_FILE = LOGS_DIR / "pipeline_state.json"
DBT_PROJECT_DIR = BASE_DIR / "dbt_project"
MLRUNS_DIR = BASE_DIR / "mlruns"
FEATURES_SNAPSHOT_PATH = BASE_DIR / "data" / "ml_features_snapshot.parquet"

# ------------------------------------------------------------------
# Pipeline -- tables et volumes attendus (contrat de donnees)
# ------------------------------------------------------------------
TABLES_ATTENDUES = [
    "Customers",
    "Accounts",
    "Transactions",
    "Loans",
    "Cards",
    "Branches",
    "Channels",
    "Interactions",
    "Complaints",
    "Offers",
]

NB_CUSTOMERS_ATTENDU = 140  # Bronze : clients reels uniquement (starter_dataset.xlsx)
NB_TXN_ATTENDU = 4419
# Gold : customer_360 = clients reels + 400 synthetiques calibres (Etape 0d/2)
NB_CUSTOMERS_360_ATTENDU = 540

# ------------------------------------------------------------------
# Seuils KPIs (justifies par EDA -- voir docs/data_dictionary.md)
# ------------------------------------------------------------------
CHURN_RECENCY_SEUIL = 60      # jours sans transaction : calibre sur distribution reelle
DELINQUENCY_DPD_SEUIL = 15    # jours de retard : DPD max observe = 30 dans les donnees
DRIFT_PSI_SEUIL = 0.2         # PSI au-dela duquel un reentrainement est declenche
SCORE_DIGITAL_SEUILS = [0, 33, 66, 99]  # bornes de score pour 0/1/2/3 canaux digitaux actifs

# ------------------------------------------------------------------
# MLOps
# ------------------------------------------------------------------
AUC_MIN_CHURN = 0.70  # AUC minimum pour valider/promouvoir un modele de churn
MLFLOW_EXPERIMENT = "databank-churn-model"
MLFLOW_TRACKING_URI = str(MLRUNS_DIR)
MODEL_REGISTRY_NAME = "databank-churn-model"

# ------------------------------------------------------------------
# Codes de retour du pipeline
# ------------------------------------------------------------------
EXIT_SUCCESS = 0   # toutes les etapes OK
EXIT_FAILURE = 1   # etape critique echouee (Bronze, Silver, Gold)
EXIT_PARTIAL = 2   # data OK, ML echoue (dashboard disponible)
