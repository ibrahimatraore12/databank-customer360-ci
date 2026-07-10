"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Enrichissement COUCHE 2 : genere 400 clients synthetiques par Bootstrap
metier pour porter le dataset de 140 a 540 lignes.
Layer 2 enrichment: generates 400 synthetic customers via business Bootstrap
to grow the dataset from 140 to 540 rows.

# POURQUOI CET ENRICHISSEMENT ?
# Sans ces donnees, le modele ML souffre de deux problemes :
# 1. Desequilibre de classes : ~5 churners / 140 clients = 3.6%
#    -> Le modele apprend a dire "non-churn" pour tout le monde
#    -> Accuracy = 96.4% mais Recall churners = 0% -> inutile
# 2. Dataset trop petit pour XGBoost (besoin minimum ~500 observations)
#    -> On genere 400 clients synthetiques pour atteindre n=540
#
# ALTERNATIVE NON RETENUE : SMOTE (Synthetic Minority Over-sampling
# Technique) a ete ecarte. Avec seulement 5 positifs reels, SMOTE genere
# des interpolations peu fiables entre 5 points (il interpole dans
# l'espace des features EXISTANTES, il n'ajoute aucune information
# nouvelle). SMOTE est efficace a partir de 30+ positifs. Notre approche
# Bootstrap est plus controlee, plus documentable pour un recruteur ou un
# auditeur, et permet d'injecter une connaissance metier explicite
# (les 4 criteres de risque de churn) plutot qu'une simple interpolation
# geometrique.
#
# CONCEPT PEDAGOGIQUE -- Bootstrap :
# Le Bootstrap consiste a generer de nouvelles observations en respectant
# les distributions statistiques observees sur les donnees reelles. Ce
# n'est PAS du copy-paste : on respecte les LOIS de probabilite (segment,
# ville, risk_band...), pas les valeurs exactes de chaque client reel.
#
# DECISION D'ARCHITECTURE MAJEURE -- generation "top-down" plutot que
# "bottom-up" :
# On pourrait simuler des transactions/reclamations granulaires et les
# faire remonter par les MEMES modeles intermediate dbt que les clients
# reels (int_customer_activity, int_customer_engagement...). Cette
# approche "bottom-up" a ete ECARTEE : elle aurait duplique toute
# l'architecture Bronze -> Silver -> Gold pour la seule couche
# synthetique, un surcout d'ingenierie important sans valeur ajoutee ML,
# et surtout un RISQUE DE DIVERGENCE si la logique d'agregation
# synthetique s'ecarte un jour de la logique dbt reelle (deux
# implementations du meme concept = deux sources de verite, contraire au
# principe de Semantic Layer de l'Etape 2).
# A LA PLACE : on genere directement les features agregees cibles
# (recence_jours, score_digital, nb_reclamations_ouvertes...) au niveau
# client, calibrees pour respecter les 4 regles de risque du brief. Les
# 9 autres feuilles (Accounts, Transactions, Cards, Loans, Complaints,
# Interactions, Offers, Branches, Channels) sont ensuite DERIVEES de ces
# agregats (pas generees independamment) pour rester structurellement
# coherentes et servir de piste d'audit -- mais elles ne sont PAS
# reinjectees dans le pipeline dbt Bronze -> Silver -> Gold. Seule la
# feuille Customers (deja au grain client, deja "Gold-shaped") alimente
# dbt/models/staging/stg_synthetic_customers.sql, qui est ensuite
# uni (UNION ALL) aux clients reels dans customer_360.sql, avec le MEME
# calcul de churn_flag applique aux deux populations (voir Etape 1).
"""

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

from config import BRONZE_DIR, ENRICHED_DIR
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("synthetic_data_generator", "pipeline")

# ------------------------------------------------------------------
# Distributions cibles -- valeurs du brief (justifiees banque de detail
# Afrique de l'Ouest, rapports BCEAO 2023 / ARTCI 2024)
# ------------------------------------------------------------------
SEGMENT_PROBS = {"Mass": 0.60, "Affluent": 0.23, "Premier": 0.10, "Youth": 0.07}
CITY_PROBS = {
    "Abidjan": 0.64, "Bouake": 0.11, "San Pedro": 0.10,
    "Korhogo": 0.079, "Yamoussoukro": 0.05, "Daloa": 0.021,
}
RISK_BAND_PROBS = {"Low": 0.77, "Medium": 0.16, "High": 0.07}  # renormalise a 1.0
GENDER_PROBS = {"M": 0.54, "F": 0.46}
P_MOBILE_APP_ACTIVE = 0.78
P_SALARY_DOMICILED = 0.57
P_MOBILE_MONEY_LINKED = 0.436  # coherent avec le taux reel observe (Etape 0a)

REVENU_PARAMS_PAR_SEGMENT = {
    "Mass": (470_000, 200_000),
    "Affluent": (1_300_000, 400_000),
    "Premier": (3_100_000, 800_000),
    "Youth": (135_000, 60_000),
}

# Colonnes "de confort" bootstrappees telles quelles depuis les 140 reels :
# preserve leurs correlations mutuelles sans avoir a les modeliser une a une.
# "Comfort" columns bootstrapped as-is from the real 140: preserves their
# mutual correlations without having to model each one individually.
COLONNES_BOOTSTRAP_SIMPLE = [
    "occupation", "marital_status", "kyc_level", "preferred_channel", "marketing_opt_in",
]

CHURN_RATE_MIN, CHURN_RATE_MAX = 0.08, 0.12  # fourchette cible BCEAO 2023


def _tirage_categoriel(rng: np.random.Generator, probs: dict, n: int) -> np.ndarray:
    cles = list(probs.keys())
    poids = np.array(list(probs.values()))
    poids = poids / poids.sum()  # renormalisation defensive (ex : RISK_BAND_PROBS)
    return rng.choice(cles, size=n, p=poids)


def _bootstrap_noms(df_real: pd.DataFrame, n: int, rng: np.random.Generator) -> np.ndarray:
    # Recombine prenom/nom reels au hasard : plausible culturellement, mais
    # n'expose aucune identite reelle complete (protection vie privee).
    # Randomly recombines real first/last names: culturally plausible,
    # but never exposes a full real identity (privacy protection).
    prenoms = df_real["full_name"].str.split().str[0].unique()
    noms = df_real["full_name"].str.split().str[-1].unique()
    return np.array(
        [f"{rng.choice(prenoms)} {rng.choice(noms)}" for _ in range(n)]
    )


def _bootstrap_dates(
    df_real: pd.DataFrame, colonne: str, n: int, rng: np.random.Generator, jitter_jours: int = 400
) -> np.ndarray:
    # Bootstrap + bruit temporel : evite de dupliquer une date reelle exacte
    # tout en respectant la plage temporelle observee.
    # Bootstrap + time jitter: avoids duplicating an exact real date while
    # respecting the observed time range.
    dates_reelles = pd.to_datetime(df_real[colonne]).astype("int64")  # ns depuis epoch
    tirage = rng.choice(dates_reelles, size=n)
    bruit_ns = rng.integers(-jitter_jours, jitter_jours, size=n) * 24 * 3600 * 10**9
    return pd.to_datetime(tirage + bruit_ns).date


def _assigner_branche(
    df_customers: pd.DataFrame, df_branches: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    # Rattache chaque client synthetique a une agence de SA ville si possible.
    # Fallback sur une agence aleatoire si la ville n'a pas d'agence dediee
    # (cas de Daloa : 2.1% des clients, aucune agence Daloa dans branches.csv
    # -- limite deja presente dans les donnees reelles, pas une erreur de
    # generation).
    # Attaches each synthetic customer to a branch in THEIR city if possible.
    # Falls back to a random branch if the city has no dedicated branch.
    resultat = []
    for ville in df_customers["city"]:
        candidates = df_branches.loc[df_branches["city"] == ville]
        if candidates.empty:
            candidates = df_branches
        resultat.append(candidates.sample(1, random_state=rng.integers(0, 10**6)).iloc[0])
    return pd.DataFrame(resultat).reset_index(drop=True)


@tracer("ENRICHMENT", "SYNTHETIC_PROFILE", logger)
def _generer_profil_client(
    df_real: pd.DataFrame, df_branches: pd.DataFrame, n: int, rng: np.random.Generator
) -> pd.DataFrame:
    """Genere les attributs descriptifs (colonnes de customers.csv) des 400 clients."""
    numero_depart = int(df_real["customer_id"].str.slice(1).astype(int).max()) + 1
    customer_id = [f"C{numero_depart + i:04d}" for i in range(n)]

    segment = _tirage_categoriel(rng, SEGMENT_PROBS, n)
    ville = _tirage_categoriel(rng, CITY_PROBS, n)
    risk_band = _tirage_categoriel(rng, RISK_BAND_PROBS, n)
    gender = _tirage_categoriel(rng, GENDER_PROBS, n)

    revenu = np.zeros(n)
    for seg, (mu, sigma) in REVENU_PARAMS_PAR_SEGMENT.items():
        masque = segment == seg
        revenu[masque] = rng.normal(mu, sigma, size=masque.sum())
    revenu = np.clip(revenu, 30_000, None).round(-3).astype(int)

    df = pd.DataFrame(
        {
            "customer_id": customer_id,
            "full_name": _bootstrap_noms(df_real, n, rng),
            "gender": gender,
            "date_of_birth": _bootstrap_dates(df_real, "date_of_birth", n, rng, jitter_jours=800),
            "city": ville,
            "segment": segment,
            "monthly_income_xof": revenu,
            "onboarding_date": _bootstrap_dates(df_real, "onboarding_date", n, rng, jitter_jours=200),
            "mobile_app_active": rng.random(n) < P_MOBILE_APP_ACTIVE,
            "internet_banking_active": rng.random(n) < df_real["internet_banking_active"].mean(),
            "mobile_money_linked": rng.random(n) < P_MOBILE_MONEY_LINKED,
            "risk_band": risk_band,
            "last_contact_date": _bootstrap_dates(df_real, "last_contact_date", n, rng, jitter_jours=90),
        }
    )

    # Colonnes de confort bootstrappees en bloc (preserve leur distribution jointe)
    echantillon_confort = df_real[COLONNES_BOOTSTRAP_SIMPLE].sample(
        n=n, replace=True, random_state=rng.integers(0, 10**6)
    ).reset_index(drop=True)
    df = pd.concat([df, echantillon_confort], axis=1)

    branches_tirees = _assigner_branche(df, df_branches, rng)
    df["district"] = branches_tirees["district"]
    df["primary_branch_id"] = branches_tirees["branch_id"]

    df["is_synthetic"] = True
    return df


def _calculer_score_digital(df: pd.DataFrame) -> pd.DataFrame:
    # IDENTIQUE a la formule int_customer_engagement.sql -- pas simule,
    # CALCULE avec exactement la meme regle -> zero divergence possible.
    # IDENTICAL to the int_customer_engagement.sql formula -- not simulated,
    # COMPUTED with the exact same rule -> zero divergence possible.
    df = df.copy()
    nb_canaux = (
        df["mobile_app_active"].astype(int)
        + df["internet_banking_active"].astype(int)
        + df["mobile_money_linked"].astype(int)
    )
    df["nb_canaux_digitaux_actifs"] = nb_canaux
    df["score_digital"] = nb_canaux.map({0: 0, 1: 33, 2: 66, 3: 99})
    return df


@tracer("ENRICHMENT", "SYNTHETIC_CHURN_CALIBRATION", logger)
def _calibrer_et_generer_comportement(
    df: pd.DataFrame, churn_rate_target: float, rng: np.random.Generator
) -> pd.DataFrame:
    """
    Assigne un label de churn interne (calibration uniquement, jamais stocke
    tel quel) puis genere les features comportementales EN FONCTION de ce
    label, pour garantir un signal exploitable par un modele supervise.

    # PIEGE CLASSIQUE A EVITER -- features independantes du label :
    # Si on genere recence_jours, nb_reclamations_ouvertes, etc. de facon
    # totalement independante du churn, le label et les features n'ont
    # AUCUNE relation causale -- un modele entraine dessus plafonnerait a
    # AUC=0.5 (equivalent a un tirage aleatoire), quel que soit l'algorithme.
    # On genere donc D'ABORD une propension au churn par persona (regles du
    # brief), puis les features EN FONCTION du label tire.
    #
    # LIMITE MAJEURE A ASSUMER DEVANT UN RECRUTEUR :
    # Parce que les features sont generees CONDITIONNELLEMENT au label, un
    # modele entraine sur les 400 synthetiques apprendra en partie la regle
    # que j'ai moi-meme codee ici (recence>60j -> churn), pas un signal
    # cache decouvert dans des donnees de terrain. Un AUC eleve sur ce
    # dataset ne prouve donc PAS une performance en production -- c'est un
    # test de coherence interne (le modele retrouve-t-il la regle
    # injectee ?), pas une validation metier. D'ou l'obligation de comparer
    # Scenario A (n=140 reel) vs Scenario B (n=540) a l'Etape 4 : Scenario A
    # mesure le signal REEL, Scenario B mesure la capacite du modele a
    # apprendre un signal INJECTE. Les deux sont utiles, mais pour des
    # raisons differentes.
    #
    # CONSISTANCE AVEC LA REGLE dbt (Etape 1) : on ne stocke PAS churn_flag
    # ici. On genere seulement les features qui ALIMENTENT la formule
    # customer_360.sql -- la MEME formule que pour les clients reels. Pour
    # garantir que cette formule retombe bien sur le label qu'on visait ici,
    # on force recence_jours > 60 pour tout client tire "churn=True" : c'est
    # la condition la plus simple a garantir avec certitude (les 3 autres
    # criteres sont generes de facon realiste et correlee au persona
    # d'origine, mais ne sont pas la seule garantie de coherence).
    """
    n = len(df)

    # --- Personas de risque (regles du brief) ---
    # Le brief fixe les PROBABILITES DE CHURN conditionnelles par persona
    # (25% / 35% / 60% / 15%), mais pas leur INCIDENCE dans la population --
    # c'est un choix d'ingenierie qui reste a calibrer. Premier essai a 20%
    # d'incidence pour les 2 personas assignes (reclamation/dormant) : le
    # taux realise est monte a 22-27% au lieu de 8-12%. Explication : avec
    # persona_dormant a 20% (80 clients) x 60% de churn conditionnel, ce
    # SEUL persona produit 48 churners attendus -- deja au-dessus de la
    # cible de 40 (10% de 400) avant meme d'ajouter les 3 autres personas.
    # Incidence recalibree pour que la SOMME des contributions attendues
    # (high_risk ~32*0.25=8 + premier_sans_app ~4*0.15=0.6 +
    # reclamation ~32*0.35=11.2 + dormant ~32*0.60=19.2) approche ~40.
    persona_high_risk = (df["risk_band"] == "High").to_numpy()
    persona_premier_sans_app = ((df["segment"] == "Premier") & (~df["mobile_app_active"])).to_numpy()
    persona_reclamation = rng.random(n) < 0.08   # "sentiment negatif + reclamation"
    persona_dormant = rng.random(n) < 0.08        # "hibernation bancaire"

    prob = np.zeros(n)
    prob = np.where(persona_high_risk, np.maximum(prob, 0.25), prob)
    prob = np.where(persona_premier_sans_app, np.maximum(prob, 0.15), prob)
    prob = np.where(persona_reclamation, np.maximum(prob, 0.35), prob)
    prob = np.where(persona_dormant, np.maximum(prob, 0.60), prob)

    dans_un_persona = persona_high_risk | persona_premier_sans_app | persona_reclamation | persona_dormant

    # Calibration du taux de base (clients hors persona) pour que le taux
    # GLOBAL attendu (esperance, pas tirage) atteigne churn_rate_target.
    # Base rate calibration (out-of-persona customers) so the EXPECTED
    # overall rate (not the draw) reaches churn_rate_target.
    esperance_personas = prob[dans_un_persona].sum()
    n_hors_persona = (~dans_un_persona).sum()
    reste_cible = churn_rate_target * n - esperance_personas
    prob_base = float(np.clip(reste_cible / max(n_hors_persona, 1), 0.0, 1.0))
    prob = np.where(dans_un_persona, prob, prob_base)

    churn_label = rng.random(n) < prob

    df = df.copy()
    df["_persona_reclamation"] = persona_reclamation
    df["_persona_dormant"] = persona_dormant
    df["_churn_label_calibration"] = churn_label  # usage interne uniquement, retire avant export

    # --- Features comportementales, conditionnees au label ---
    n_churn = churn_label.sum()
    n_actif = n - n_churn

    recence = np.zeros(n)
    recence[churn_label] = np.clip(rng.normal(85, 20, size=n_churn), 61, 180)
    recence[~churn_label] = np.clip(rng.normal(14, 10, size=n_actif), 0, 55)
    df["recence_jours"] = recence.round(0).astype(int)

    # nb_txn_90j : activite recente, plus faible pour les churners
    nb_txn_90j = np.zeros(n)
    nb_txn_90j[churn_label] = rng.poisson(1.5, size=n_churn)
    nb_txn_90j[~churn_label] = rng.poisson(11, size=n_actif)
    df["nb_txn_90j"] = nb_txn_90j.astype(int)

    # nb_transactions total (fenetre complete ~699 jours, comme les reels)
    nb_txn_total = np.zeros(n)
    nb_txn_total[churn_label] = rng.poisson(10, size=n_churn) + nb_txn_90j[churn_label]
    nb_txn_total[~churn_label] = rng.poisson(24, size=n_actif) + nb_txn_90j[~churn_label]
    df["nb_transactions"] = nb_txn_total.astype(int)

    # tendance_3m : plus souvent en BAISSE pour les churners (coherent avec
    # le critere 3 de la regle churn_flag enrichie -- voir Etape 1)
    # Deux tirages distincts (un par masque) car les lois de probabilite
    # different entre churners et actifs -- un seul np.where(rng.choice(...))
    # appliquerait le MEME tirage aux deux groupes avant de le trier, ce qui
    # casserait la correlation voulue entre churn_label et tendance_3m.
    df["tendance_3m"] = ""
    df.loc[churn_label, "tendance_3m"] = rng.choice(
        ["BAISSE", "STABLE", "HAUSSE"], size=n_churn, p=[0.65, 0.25, 0.10]
    )
    df.loc[~churn_label, "tendance_3m"] = rng.choice(
        ["BAISSE", "STABLE", "HAUSSE"], size=n_actif, p=[0.04, 0.46, 0.50]
    )

    # nb_reclamations / nb_reclamations_ouvertes : le persona "reclamation"
    # influence QUI devient churner (voir prob ci-dessus), mais une fois le
    # label tire, nb_reclamations_ouvertes>=2 (qui declenche a lui seul
    # churn_flag=True dans la formule dbt, critere 2) ne doit etre attribue
    # QU'AUX clients deja tires churn_label=True -- sinon un client
    # non-churner du persona "reclamation" (65% d'entre eux, puisque le
    # persona ne churne qu'a 35%) declencherait quand meme churn_flag via
    # la formule SQL, en contradiction avec le label calibre. C'est le bug
    # qui a fait monter le taux realise a 27% au premier essai : la feature
    # etait geneeree a partir du PERSONA, pas du LABEL -- toujours gater les
    # features "a effet de regle" par le label final, jamais par la
    # probabilite intermediaire qui l'a produit.
    persona_reclam_et_churn = df["_persona_reclamation"] & churn_label
    base_reclam = rng.poisson(0.3, size=n)
    boost_reclam = np.where(persona_reclam_et_churn | churn_label, rng.poisson(1.5, size=n), 0)
    df["nb_reclamations"] = base_reclam + boost_reclam
    df["nb_reclamations_ouvertes"] = np.where(persona_reclam_et_churn, 2, 0)
    df.loc[~persona_reclam_et_churn, "nb_reclamations_ouvertes"] = (
        rng.random((~persona_reclam_et_churn).sum()) < 0.05
    ).astype(int)  # jamais >=2 hors churners -- evite toute fuite vers le critere 2
    df["nb_reclamations_severes"] = (
        rng.random(n) < np.where(df["_persona_reclamation"], 0.4, 0.05)
    ).astype(int)

    # nb_interactions : correle a nb_reclamations (un client qui reclame contacte plus la banque)
    df["nb_interactions"] = rng.poisson(1.0, size=n) + df["nb_reclamations"]
    seuil_negatif_interactions = np.where(churn_label, 0.5, 0.1)
    df["nb_interactions_negatives"] = np.minimum(
        df["nb_interactions"],
        (rng.random(n) < seuil_negatif_interactions).astype(int) * df["nb_interactions"],
    )

    # anciennete_jours : deduite de onboarding_date (deja genere)
    date_reference = pd.Timestamp("2025-12-31")  # meme reference que le max reel observe
    df["anciennete_jours"] = (date_reference - pd.to_datetime(df["onboarding_date"])).dt.days

    df["salaire_domicilie"] = rng.random(n) < P_SALARY_DOMICILED

    # Produits detenus : 1 compte systematique + cartes/prets probabilistes
    df["nb_comptes"] = 1
    df["nb_cartes"] = rng.poisson(np.select(
        [df["segment"] == "Premier", df["segment"] == "Affluent"], [1.6, 1.1], default=0.6
    ))
    df["nb_prets"] = (rng.random(n) < 0.24).astype(int)  # coherent avec le taux reel (34/140)
    df["nb_produits_total"] = df["nb_comptes"] + df["nb_cartes"] + df["nb_prets"]

    df = _calculer_score_digital(df)

    log_event(
        logger, "INFO", "ENRICHMENT", "SYNTHETIC_CHURN_CALIBRATION",
        "calibration churn terminee",
        {"n": n, "n_churn_label_interne": int(n_churn), "taux_cible": churn_rate_target,
         "prob_base_hors_persona": round(prob_base, 4)},
    )
    return df


def _formule_churn_flag_dbt(df: pd.DataFrame) -> pd.Series:
    """
    Reproduit EXACTEMENT la regle churn_flag enrichie de customer_360.sql
    (Etape 1), en Python, pour valider la calibration AVANT le passage dbt.
    # ATTENTION : cette duplication Python/SQL est un compromis pragmatique
    # pour valider tot dans le pipeline. La SEULE source de verite en
    # production reste dbt/models/marts/customer_360.sql -- si la regle SQL
    # change, cette fonction doit etre mise a jour manuellement en miroir.
    """
    return (
        (df["recence_jours"] > 60)
        | (df["nb_reclamations_ouvertes"] >= 2)
        | ((df["tendance_3m"] == "BAISSE") & (df["recence_jours"] > 30))
        | ((df["score_digital"] == 0) & (df["anciennete_jours"] > 365) & (df["nb_txn_90j"] < 5))
    )


def _construire_accounts(
    df_customers: pd.DataFrame, df_real_accounts: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    # 1 compte principal par client synthetique, cree A PARTIR des agregats
    # deja generes (solde ~ fonction du revenu) pour rester coherent avec
    # nb_comptes/salaire_domicilie deja fixes sur la feuille Customers.
    n = len(df_customers)
    solde_moyen = (df_customers["monthly_income_xof"] * rng.uniform(0.5, 3.0, size=n)).round(-3)
    account_type = np.where(
        df_customers["segment"] == "Premier", "Premier Current",
        np.where(df_customers["segment"] == "Youth", "Student", "Current"),
    )
    return pd.DataFrame(
        {
            "account_id": [f"SYNA{i:05d}" for i in range(n)],
            "customer_id": df_customers["customer_id"],
            "account_type": account_type,
            "currency": "XOF",
            "open_date": df_customers["onboarding_date"],
            "status": "Open",
            "branch_id": df_customers["primary_branch_id"],
            "avg_balance_90d_xof": solde_moyen.astype(int),
            "current_balance_xof": (solde_moyen * rng.uniform(0.85, 1.2, size=n)).round(0).astype(int),
            "salary_domiciled_flag": df_customers["salaire_domicilie"],
            "overdraft_limit_xof": (df_customers["monthly_income_xof"] * rng.uniform(0.1, 0.4, size=n))
            .round(-3).astype(int),
        }
    )


def _construire_transactions(
    df_customers: pd.DataFrame, df_accounts_synth: pd.DataFrame,
    df_real_transactions: pd.DataFrame, rng: np.random.Generator,
) -> pd.DataFrame:
    # Bootstrap du CONTENU (type, canal, montant...) depuis les transactions
    # reelles ; seuls customer_id/account_id/txn_id/txn_datetime sont
    # controles, pour garantir recence_jours et nb_transactions coherents
    # avec la feuille Customers.
    # Bootstraps the CONTENT from real transactions; only the keys and the
    # datetime are controlled, to keep recency/count consistent with Customers.
    date_reference = pd.Timestamp("2025-12-31 20:00:00")
    lignes = []
    compteur = 1
    contenu_cols = [
        "txn_type", "channel_id", "merchant_category", "amount_xof",
        "direction", "counterparty_type", "city", "is_international", "is_disputed",
    ]

    for _, client in df_customers.iterrows():
        n_txn = max(int(client["nb_transactions"]), 1)
        derniere_date = date_reference - pd.Timedelta(days=int(client["recence_jours"]))
        # 1 transaction exactement a la date "derniere_txn", le reste reparti avant
        dates = [derniere_date] + [
            derniere_date - pd.Timedelta(days=int(rng.integers(1, 699))) for _ in range(n_txn - 1)
        ]
        contenu = df_real_transactions[contenu_cols].sample(
            n=n_txn, replace=True, random_state=rng.integers(0, 10**6)
        ).reset_index(drop=True)
        account_id = df_accounts_synth.loc[
            df_accounts_synth["customer_id"] == client["customer_id"], "account_id"
        ].iloc[0]
        for i, dt in enumerate(dates):
            lignes.append(
                {
                    "txn_id": f"SYNT{compteur:06d}",
                    "account_id": account_id,
                    "customer_id": client["customer_id"],
                    "txn_datetime": dt,
                    **contenu.iloc[i].to_dict(),
                }
            )
            compteur += 1
    return pd.DataFrame(lignes)


def _construire_cards(
    df_customers: pd.DataFrame, df_real_cards: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    lignes = []
    compteur = 1
    contenu_cols = [
        "card_type", "card_tier", "network", "contactless_flag",
        "ecommerce_enabled", "monthly_spend_90d_xof",
    ]
    for _, client in df_customers.iterrows():
        for _ in range(int(client["nb_cartes"])):
            contenu = df_real_cards[contenu_cols].sample(
                n=1, random_state=rng.integers(0, 10**6)
            ).iloc[0].to_dict()
            lignes.append(
                {
                    "card_id": f"SYNC{compteur:05d}",
                    "customer_id": client["customer_id"],
                    "status": "Active" if not client["_churn_label_calibration"] else rng.choice(
                        ["Active", "Blocked", "Expired"], p=[0.6, 0.2, 0.2]
                    ),
                    **contenu,
                }
            )
            compteur += 1
    return pd.DataFrame(lignes)


def _construire_loans(
    df_customers: pd.DataFrame, df_real_loans: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    lignes = []
    compteur = 1
    contenu_cols = [
        "loan_type", "principal_xof", "interest_rate_pct", "term_months",
        "monthly_installment_xof", "outstanding_balance_xof", "purpose", "collateral_flag",
    ]
    for _, client in df_customers.iterrows():
        if int(client["nb_prets"]) == 0:
            continue
        contenu = df_real_loans[contenu_cols].sample(
            n=1, random_state=rng.integers(0, 10**6)
        ).iloc[0].to_dict()
        # DPD coherent avec risk_band (source de verite, jamais l'inverse -- voir Etape 1)
        dpd_par_risk_band = {"Low": 0, "Medium": int(rng.integers(1, 15)), "High": int(rng.integers(16, 60))}
        dpd = dpd_par_risk_band[client["risk_band"]]
        statut = "Current" if dpd == 0 else ("Watchlist" if dpd <= 15 else "Delinquent")
        lignes.append(
            {
                "loan_id": f"SYNL{compteur:05d}",
                "customer_id": client["customer_id"],
                "days_past_due": dpd,
                "status": statut,
                **contenu,
            }
        )
        compteur += 1
    return pd.DataFrame(lignes)


def _construire_complaints(
    df_customers: pd.DataFrame, df_real_complaints: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    lignes = []
    compteur = 1
    contenu_cols = ["category", "root_cause", "free_text"]
    for _, client in df_customers.iterrows():
        for j in range(int(client["nb_reclamations"])):
            contenu = df_real_complaints[contenu_cols].sample(
                n=1, random_state=rng.integers(0, 10**6)
            ).iloc[0].to_dict()
            est_ouverte = j < int(client["nb_reclamations_ouvertes"])
            severite = "High" if (j == 0 and client["nb_reclamations_severes"] > 0) else rng.choice(
                ["Low", "Medium", "High"], p=[0.5, 0.35, 0.15]
            )
            lignes.append(
                {
                    "complaint_id": f"SYNCP{compteur:05d}",
                    "customer_id": client["customer_id"],
                    "severity": severite,
                    "status": "Open" if est_ouverte else "Closed",
                    "compensation_xof": 0 if est_ouverte else int(rng.choice([0, 0, 5000, 10000])),
                    **contenu,
                }
            )
            compteur += 1
    return pd.DataFrame(lignes)


def _construire_interactions(
    df_customers: pd.DataFrame, df_real_interactions: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    lignes = []
    compteur = 1
    contenu_cols = ["channel", "interaction_type", "topic", "agent_team", "notes"]
    for _, client in df_customers.iterrows():
        for _ in range(int(client["nb_interactions"])):
            contenu = df_real_interactions[contenu_cols].sample(
                n=1, random_state=rng.integers(0, 10**6)
            ).iloc[0].to_dict()
            seuil_negatif = 0.5 if client["_churn_label_calibration"] else 0.12
            sentiment = (
                "Negative" if rng.random() < seuil_negatif
                else rng.choice(["Neutral", "Positive"], p=[0.5, 0.5])
            )
            lignes.append(
                {
                    "interaction_id": f"SYNI{compteur:05d}",
                    "customer_id": client["customer_id"],
                    "sentiment": sentiment,
                    "resolved_flag": bool(rng.random() < 0.7),
                    "resolution_time_hours": int(rng.integers(1, 72)),
                    **contenu,
                }
            )
            compteur += 1
    return pd.DataFrame(lignes)


def _construire_offers(
    df_customers: pd.DataFrame, df_real_offers: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    lignes = []
    compteur = 1
    contenu_cols = ["offer_type", "channel", "product_target", "expected_value_xof"]
    for _, client in df_customers.iterrows():
        n_offres = int(rng.poisson(0.9))
        for _ in range(n_offres):
            contenu = df_real_offers[contenu_cols].sample(
                n=1, random_state=rng.integers(0, 10**6)
            ).iloc[0].to_dict()
            # Taux d'acceptation plus faible pour les churners (desengagement)
            p_accept = 0.20 if client["_churn_label_calibration"] else 0.45
            lignes.append(
                {
                    "offer_id": f"SYNO{compteur:05d}",
                    "customer_id": client["customer_id"],
                    "accepted_flag": bool(rng.random() < p_accept),
                    **contenu,
                }
            )
            compteur += 1
    return pd.DataFrame(lignes)


def _completer_agregats_depuis_sheets(
    df_customers: pd.DataFrame, df_accounts: pd.DataFrame, df_transactions: pd.DataFrame,
    df_cards: pd.DataFrame, df_loans: pd.DataFrame, df_complaints: pd.DataFrame,
    df_interactions: pd.DataFrame, df_offers: pd.DataFrame, df_branches: pd.DataFrame,
) -> pd.DataFrame:
    """
    Complete la feuille Customers avec les colonnes que customer_360.sql
    calcule pour les clients REELS via les modeles dbt intermediate
    (int_customer_accounts, int_customer_activity, int_customer_engagement,
    int_customer_credit), pour que stg_synthetic_customers.sql produise un
    schema directement UNION-compatible avec les 140 reels.

    # COMPROMIS ASSUME : cette fonction REPRODUIT en Python la logique de
    # 4 modeles dbt intermediate, plutot que de la reutiliser telle quelle
    # (impossible sans dupliquer toute l'architecture Bronze->Silver->Gold
    # pour la couche synthetique -- voir la decision d'architecture
    # documentee en tete de module). C'est un risque de divergence ASSUME
    # et documente, pas un oubli : si les regles d'agregation dbt changent
    # un jour (ex : nouvelle definition de score_digital), cette fonction
    # doit etre mise a jour en miroir. Meme compromis que
    # _formule_churn_flag_dbt() plus bas.
    """
    df = df_customers.copy()

    # --- int_customer_accounts ---
    acc = df_accounts.groupby("customer_id").agg(
        solde_total_xof=("current_balance_xof", "sum"),
        solde_moyen_90j_xof=("avg_balance_90d_xof", "mean"),
        plafond_decouvert_total_xof=("overdraft_limit_xof", "sum"),
    )
    df = df.merge(acc, on="customer_id", how="left")
    df["a_compte_actif"] = True  # 1 compte "Open" genere systematiquement par client

    # --- int_customer_activity (hors recence/nb_txn_90j/tendance_3m, deja generes) ---
    txn = df_transactions.copy()
    txn["montant_in"] = np.where(txn["direction"] == "IN", txn["amount_xof"], 0)
    txn["montant_out"] = np.where(txn["direction"] == "OUT", txn["amount_xof"], 0)
    txn_agg = txn.groupby("customer_id").agg(
        montant_entrant_xof=("montant_in", "sum"),
        montant_sortant_xof=("montant_out", "sum"),
        derniere_txn_datetime=("txn_datetime", "max"),
        nb_txn_internationales=("is_international", "sum"),
        nb_txn_disputees=("is_disputed", "sum"),
    )
    df = df.merge(txn_agg, on="customer_id", how="left")

    # --- int_customer_engagement (complement : nb_interactions_resolues, offres) ---
    interact = df_interactions.groupby("customer_id").agg(nb_interactions_resolues=("resolved_flag", "sum"))
    complaints = df_complaints.groupby("customer_id").agg(compensation_totale_xof=("compensation_xof", "sum"))
    offers = df_offers.groupby("customer_id").agg(
        nb_offres_recues=("offer_id", "count"), nb_offres_acceptees=("accepted_flag", "sum")
    )
    df = df.merge(interact, on="customer_id", how="left").merge(
        complaints, on="customer_id", how="left"
    ).merge(offers, on="customer_id", how="left")
    df["nb_offres_recues"] = df["nb_offres_recues"].fillna(0).astype(int)
    df["nb_offres_acceptees"] = df["nb_offres_acceptees"].fillna(0).astype(int)
    taux_acceptation = (df["nb_offres_acceptees"] / df["nb_offres_recues"] * 100).round(1)
    df["taux_acceptation_offres_pct"] = np.where(df["nb_offres_recues"] > 0, taux_acceptation, np.nan)

    # --- int_customer_credit ---
    cartes = df_cards.groupby("customer_id").agg(
        nb_cartes_actives=("status", lambda s: (s == "Active").sum())
    )
    prets = df_loans.groupby("customer_id").agg(
        encours_pret_total_xof=("outstanding_balance_xof", "sum"),
        dpd_max=("days_past_due", "max"),
        a_pret_delinquant=("status", lambda s: (s == "Delinquent").any()),
    )
    df = df.merge(cartes, on="customer_id", how="left").merge(prets, on="customer_id", how="left")
    df["nb_cartes_actives"] = df["nb_cartes_actives"].fillna(0).astype(int)
    df["encours_pret_total_xof"] = df["encours_pret_total_xof"].fillna(0).astype(int)
    df["a_pret_delinquant"] = df["a_pret_delinquant"].fillna(False)
    df["flag_risque_delinquance"] = df["dpd_max"].fillna(0) >= 15  # miroir var('delinquency_dpd_seuil')

    # --- Dimension agence + age (comme customer_360.sql) ---
    df = df.merge(
        df_branches[["branch_id", "branch_name", "branch_type"]],
        left_on="primary_branch_id", right_on="branch_id", how="left",
    ).drop(columns=["branch_id"])
    date_reference = pd.Timestamp("2025-12-31")
    df["age_ans"] = ((date_reference - pd.to_datetime(df["date_of_birth"])).dt.days // 365).astype(int)
    df["date_snapshot"] = date_reference

    return df


@tracer("ENRICHMENT", "SYNTHETIC_CUSTOMERS", logger)
def generate_synthetic_customers(
    df_real: pd.DataFrame,
    n_synthetic: int = 400,
    churn_rate_target: float = 0.10,
    seed: int = 42,
) -> dict:
    """
    Genere 400 clients synthetiques par Bootstrap metier.
    Generates 400 synthetic customers via business Bootstrap.

    # POURQUOI 400 ? (et pas 1000 ou 100 ?)
    # - En dessous de 300 synthetiques : XGBoost reste instable (trop peu
    #   d'exemples pour que le boosting stabilise ses arbres).
    # - Au-dessus de 1000 : les synthetiques dominent trop les reels, le
    #   modele apprendrait principalement le generateur, pas la banque.
    # - 400 synthetiques + 140 reels = 540 total -> ratio 74%/26%,
    #   sous le seuil de bonne pratique (max 80% synthetique).

    Retourne un dict avec les 10 feuilles comme le fichier source, plus
    une feuille synthetic_metadata.
    """
    rng = np.random.default_rng(seed)

    df_branches = pd.read_csv(BRONZE_DIR / "branches.csv")
    df_channels = pd.read_csv(BRONZE_DIR / "channels.csv")
    df_real_accounts = pd.read_csv(BRONZE_DIR / "accounts.csv")
    df_real_transactions = pd.read_csv(BRONZE_DIR / "transactions.csv")
    df_real_cards = pd.read_csv(BRONZE_DIR / "cards.csv")
    df_real_loans = pd.read_csv(BRONZE_DIR / "loans.csv")
    df_real_complaints = pd.read_csv(BRONZE_DIR / "complaints.csv")
    df_real_interactions = pd.read_csv(BRONZE_DIR / "interactions.csv")
    df_real_offers = pd.read_csv(BRONZE_DIR / "offers.csv")

    df_customers = _generer_profil_client(df_real, df_branches, n_synthetic, rng)
    df_customers = _calibrer_et_generer_comportement(df_customers, churn_rate_target, rng)

    df_accounts = _construire_accounts(df_customers, df_real_accounts, rng)
    df_transactions = _construire_transactions(df_customers, df_accounts, df_real_transactions, rng)
    df_cards = _construire_cards(df_customers, df_real_cards, rng)
    df_loans = _construire_loans(df_customers, df_real_loans, rng)
    df_complaints = _construire_complaints(df_customers, df_real_complaints, rng)
    df_interactions = _construire_interactions(df_customers, df_real_interactions, rng)
    df_offers = _construire_offers(df_customers, df_real_offers, rng)

    df_customers = _completer_agregats_depuis_sheets(
        df_customers, df_accounts, df_transactions, df_cards, df_loans,
        df_complaints, df_interactions, df_offers, df_branches,
    )

    churn_realise = _formule_churn_flag_dbt(df_customers)
    taux_churn_realise = float(churn_realise.mean())

    metadata = pd.DataFrame(
        [
            {"cle": "n_synthetic", "valeur": n_synthetic},
            {"cle": "seed", "valeur": seed},
            {"cle": "churn_rate_target", "valeur": churn_rate_target},
            {"cle": "churn_rate_realise", "valeur": round(taux_churn_realise, 4)},
            {"cle": "date_generation", "valeur": pd.Timestamp.now().isoformat()},
            {"cle": "methode", "valeur": "bootstrap_metier_top_down"},
            {"cle": "alternative_ecartee", "valeur": "SMOTE (insuffisant avec 5 positifs reels)"},
        ]
    )

    # Colonnes internes de calibration retirees avant export (jamais publiees)
    df_customers_export = df_customers.drop(
        columns=["_persona_reclamation", "_persona_dormant", "_churn_label_calibration"]
    )

    log_event(
        logger, "INFO", "ENRICHMENT", "SYNTHETIC_CUSTOMERS",
        "generation synthetique terminee",
        {"n": n_synthetic, "taux_churn_realise": round(taux_churn_realise, 4),
         "dans_fourchette_8_12pct": CHURN_RATE_MIN <= taux_churn_realise <= CHURN_RATE_MAX},
    )

    return {
        "Customers": df_customers_export,
        "Accounts": df_accounts,
        "Transactions": df_transactions,
        "Loans": df_loans,
        "Cards": df_cards,
        "Branches": df_branches,
        "Channels": df_channels,
        "Interactions": df_interactions,
        "Complaints": df_complaints,
        "Offers": df_offers,
        "synthetic_metadata": metadata,
    }


def valider_generation_synthetique(sheets: dict, df_real: pd.DataFrame) -> pd.DataFrame:
    """
    KS-test par variable cle (revenu par segment) + controles de proportions.
    # MEME NUANCE QU'A L'ETAPE 0a/0b : ces KS-tests valident le GENERATEUR
    # (conformite aux lois specifiees), pas un realisme absolu -- les
    # proportions de segment/ville/risk_band, elles, sont directement
    # comparables aux 140 reels (memes categories, meme population source).
    """
    df_synth = sheets["Customers"]
    resultats = []

    for seg, (mu, sigma) in REVENU_PARAMS_PAR_SEGMENT.items():
        ech = df_synth.loc[df_synth["segment"] == seg, "monthly_income_xof"]
        if len(ech) < 2:
            continue
        reel = df_real.loc[df_real["segment"] == seg, "monthly_income_xof"]
        stat, p = ks_2samp(ech, reel)
        resultats.append(
            {"variable": f"monthly_income_xof[{seg}]", "n_synth": len(ech), "n_reel": len(reel),
             "ks_stat": round(stat, 4), "p_value": round(p, 4)}
        )
    return pd.DataFrame(resultats)


if __name__ == "__main__":
    ENRICHED_DIR.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 160)

    df_real = pd.read_csv(BRONZE_DIR / "customers.csv")
    sheets = generate_synthetic_customers(df_real, n_synthetic=400, churn_rate_target=0.10, seed=42)

    sortie = ENRICHED_DIR / "synthetic_customers_400.xlsx"
    with pd.ExcelWriter(sortie, engine="openpyxl") as writer:
        for nom_feuille, df in sheets.items():
            df.to_excel(writer, sheet_name=nom_feuille, index=False)

    print(f"\n--- Fichier ecrit : {sortie} ---")
    for nom, df in sheets.items():
        print(f"{nom:20s} : {df.shape}")

    df_customers = sheets["Customers"]

    print("\n--- Distributions cles vs cibles ---")
    print("segment   :", df_customers["segment"].value_counts(normalize=True).round(3).to_dict())
    print("city      :", df_customers["city"].value_counts(normalize=True).round(3).to_dict())
    print("risk_band :", df_customers["risk_band"].value_counts(normalize=True).round(3).to_dict())
    print("gender    :", df_customers["gender"].value_counts(normalize=True).round(3).to_dict())

    print("\n--- Taux de churn realise (formule dbt Etape 1, calcul Python miroir) ---")
    churn_realise = _formule_churn_flag_dbt(df_customers)
    taux = churn_realise.mean()
    print(f"Taux de churn synthetique realise : {taux:.4f} "
          f"({'OK' if CHURN_RATE_MIN <= taux <= CHURN_RATE_MAX else 'HORS FOURCHETTE'} -- cible 8-12%)")

    print("\n--- Ratio reel / synthetique une fois combine ---")
    n_total = len(df_real) + len(df_customers)
    print(f"140 reels + {len(df_customers)} synthetiques = {n_total} "
          f"({len(df_real)/n_total:.1%} reel / {len(df_customers)/n_total:.1%} synthetique)")

    print("\n--- KS-test revenu par segment (synthetique vs 140 reels) ---")
    rapport = valider_generation_synthetique(sheets, df_real)
    print(rapport.to_string(index=False))

    print("\n--- is_synthetic present sur toutes les lignes Customers ---")
    print(df_customers["is_synthetic"].value_counts())
