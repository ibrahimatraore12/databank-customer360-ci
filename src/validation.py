"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Regles de validation du pipeline : separe les erreurs bloquantes
(interrompent le pipeline, sys.exit 1) des avertissements non bloquants
(le pipeline continue, avertissements reportes dans pipeline_state.json).

Les erreurs bloquantes sont de simples ValueError : pas de classe
d'exception dediee, le message suffit a distinguer les cas.
Blocking errors are plain ValueError: no dedicated exception class,
the message is enough to tell the cases apart.
"""

from config import NB_CUSTOMERS_360_ATTENDU, NB_CUSTOMERS_ATTENDU, NB_TXN_ATTENDU, TABLES_ATTENDUES
from src.logger import log_event, setup_logger

logger = setup_logger("validation", "pipeline")

# Cles primaires / etrangeres qui ne doivent jamais etre nulles
# Primary/foreign keys that must never be null
CLES_CRITIQUES = {
    "Customers": ["customer_id"],
    "Accounts": ["account_id", "customer_id"],
    "Transactions": ["txn_id", "account_id", "customer_id"],
    "Loans": ["loan_id", "customer_id"],
    "Cards": ["card_id", "customer_id"],
    "Branches": ["branch_id"],
    "Channels": ["channel_id"],
    "Interactions": ["interaction_id", "customer_id"],
    "Complaints": ["complaint_id", "customer_id"],
    "Offers": ["offer_id", "customer_id"],
}


# ------------------------------------------------------------------
# Regles bloquantes
# ------------------------------------------------------------------
def valider_tables_presentes(tables):
    # Verifie qu'aucune table attendue ne manque apres l'ingestion
    # Checks that no expected table is missing after ingestion
    manquantes = [t for t in TABLES_ATTENDUES if t not in tables]
    if manquantes:
        raise ValueError(f"Tables manquantes apres ingestion : {manquantes}")


def valider_cles_critiques(tables):
    # customer_id (et autres cles primaires/etrangeres) ne doivent jamais etre nuls
    # customer_id (and other primary/foreign keys) must never be null
    for table, colonnes in CLES_CRITIQUES.items():
        df = tables[table]
        for colonne in colonnes:
            n_nuls = int(df[colonne].isna().sum())
            if n_nuls > 0:
                raise ValueError(
                    f"{n_nuls} valeur(s) nulle(s) dans {table}.{colonne} (cle critique)"
                )


def valider_customer_360(nb_lignes):
    # Le mart customer_360 doit toujours contenir exactement 540 clients
    # (140 reels + 400 synthetiques calibres, Etape 0d/2) -- pas 140 : ce
    # chiffre a change avec l'enrichissement V2, contrairement au compte
    # Bronze (valider_volumetrie ci-dessous), qui lui reste bien a 140
    # puisque le fichier source xlsx n'a pas change.
    # The customer_360 mart must always contain exactly 540 customers
    # (140 real + 400 calibrated synthetic) -- not 140, which is the
    # unchanged Bronze-layer count checked by valider_volumetrie below.
    if nb_lignes != NB_CUSTOMERS_360_ATTENDU:
        raise ValueError(
            f"customer_360 : {nb_lignes} lignes (attendu {NB_CUSTOMERS_360_ATTENDU})"
        )


def valider_dbt_run(succes, message=""):
    # Un dbt run en echec est toujours bloquant (Silver ou Gold)
    # A failed dbt run is always blocking (Silver or Gold)
    if not succes:
        raise ValueError(f"dbt run a echoue : {message}")


def valider_dbt_test(nb_echecs, message=""):
    # Le moindre test dbt en echec est bloquant
    # Any failing dbt test is blocking
    if nb_echecs > 0:
        raise ValueError(f"dbt test : {nb_echecs} test(s) en echec. {message}")


# ------------------------------------------------------------------
# Avertissements non bloquants
# ------------------------------------------------------------------
def valider_volumetrie(tables):
    # Ecarts de volumetrie vs contrat de donnees -> avertissement (non bloquant)
    # Volume drift vs the data contract -> warning (non-blocking)
    avertissements = []
    n_customers = len(tables["Customers"])
    n_txn = len(tables["Transactions"])
    if n_customers != NB_CUSTOMERS_ATTENDU:
        avertissements.append({
            "type": "volumetrie",
            "message": f"Customers : {n_customers} lignes (attendu {NB_CUSTOMERS_ATTENDU})",
        })
    if n_txn != NB_TXN_ATTENDU:
        avertissements.append({
            "type": "volumetrie",
            "message": f"Transactions : {n_txn} lignes (attendu {NB_TXN_ATTENDU})",
        })
    return avertissements


def valider_nulls_non_critiques(tables):
    # Compte les valeurs nulles sur les colonnes non critiques -> avertissement
    # Counts null values on non-critical columns -> warning
    avertissements = []
    for table, df in tables.items():
        critiques = set(CLES_CRITIQUES.get(table, []))
        for colonne in df.columns:
            if colonne in critiques:
                continue
            n_nuls = int(df[colonne].isna().sum())
            if n_nuls > 0:
                avertissements.append({
                    "type": "valeurs_nulles_non_critiques",
                    "message": (
                        f"{table}.{colonne} : {n_nuls} valeur(s) nulle(s) "
                        "(imputee(s) en Silver)"
                    ),
                })
    return avertissements


# ------------------------------------------------------------------
# Point d'entree
# ------------------------------------------------------------------
def valider_bronze(tables):
    # Appele par run_pipeline.py juste apres l'ingestion Bronze
    # Called by run_pipeline.py right after the Bronze ingestion
    # Leve ValueError si une regle bloquante est violee, sinon retourne
    # la liste des avertissements non bloquants.
    # Raises ValueError if a blocking rule is violated, otherwise returns
    # the list of non-blocking warnings.
    valider_tables_presentes(tables)
    valider_cles_critiques(tables)

    avertissements = valider_volumetrie(tables) + valider_nulls_non_critiques(tables)

    for avert in avertissements:
        log_event(logger, "WARNING", "BRONZE", "VALIDATION", avert["message"], avert)

    log_event(
        logger, "INFO", "BRONZE", "VALIDATION", "validation Bronze terminee",
        {"avertissements": len(avertissements)},
    )
    return avertissements
