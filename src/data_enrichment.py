"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Enrichissement COUCHE 1 : ajoute des colonnes synthetiques realistes sur les
140 clients REELS (aucun client n'est invente ici, seuls les attributs le sont).
Layer 1 enrichment: adds realistic synthetic columns on the 140 REAL customers
(no customer is invented here, only some of their attributes are).

# POURQUOI CET ENRICHISSEMENT ?
# Le dataset source connait mobile_money_linked (Booleen : le client a-t-il
# lie un compte Mobile Money) mais pas son usage reel. Sans volume, le
# modele de churn et le moteur NBA ignorent un canal d'engagement majeur
# pour 44% des clients.
#
# ALTERNATIVE NON RETENUE : laisser mobile_money_linked tel quel (booleen
# seul) a ete ecarte car un signal binaire ne distingue pas un client
# "leger" d'un client "power user" Mobile Money -- perte d'information
# pour le scoring de risque digital.
#
# IMPACT BUSINESS : ameliore la precision du NBA pour les clients digitaux
# et permet de cibler les offres Mobile Money (ex : upsell vers compte
# courant pour les gros volumes MM chez les non-bancarises classiques).
#
# LIMITE : ces valeurs sont ESTIMEES, pas mesurees. En production, cette
# colonne viendrait d'un flux API operateur (Orange Money / MTN / Wave)
# ou d'un agregateur type MFS Africa. Le flag mm_donnee_estimee=True
# permet de tracer cette limite dans toute analyse en aval.
"""

import numpy as np
import pandas as pd
from scipy.stats import kstest, norm

from config import BRONZE_DIR, ENRICHED_DIR
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("data_enrichment", "pipeline")

# Parts de marche Mobile Money en Cote d'Ivoire (source ARTCI 2024)
# Mobile Money market shares in Ivory Coast (ARTCI 2024 source)
MM_PARTS_MARCHE = {
    "Orange Money": 0.55,
    "MTN MoMo": 0.30,
    "Wave": 0.15,
}

# Volume mensuel moyen (mu, sigma) en XOF, par segment -- issu de l'EDA reelle
# Average monthly volume (mu, sigma) in XOF, by segment -- derived from real EDA
MM_VOLUME_PARAMS_PAR_SEGMENT = {
    "Mass": (50_000, 20_000),
    "Affluent": (150_000, 50_000),
    "Premier": (400_000, 100_000),
    "Youth": (30_000, 15_000),
}


@tracer("ENRICHMENT", "MOBILE_MONEY", logger)
def generate_mobile_money_data(df_customers: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """
    Genere des donnees Mobile Money synthetiques realistes pour les 140 clients reels.
    Generates realistic synthetic Mobile Money data for the 140 real customers.

    # CONCEPT : Generation conditionnelle (conditional simulation)
    # On ne tire pas un volume au hasard pour tout le monde : on conditionne
    # le tirage par segment (Mass/Affluent/Premier/Youth), car le pouvoir
    # d'achat -- donc le volume Mobile Money -- varie fortement par segment.
    # Analogie bancaire : c'est comme estimer le solde moyen d'un compte
    # sans le connaitre, mais en sachant que "Premier" epargne plus que
    # "Youth" -- on affine l'estimation avec ce qu'on sait deja du client.

    Seuls les clients mobile_money_linked=True recoivent un operateur et un
    volume > 0. Generer un volume pour un client sans compte Mobile Money
    n'aurait pas de sens (on halluciner une donnee, pas l'estimer).
    Only mobile_money_linked=True customers get a provider and volume > 0.

    Parametres / Parameters
    ----------
    df_customers : DataFrame issu de data/bronze/customers.csv (doit contenir
        customer_id, segment, mobile_money_linked)
    seed : graine aleatoire -- reproductibilite obligatoire (auditabilite bancaire)
           random seed -- reproducibility is mandatory (banking auditability)

    Retourne / Returns
    -------
    DataFrame avec : customer_id, mobile_money_provider, mobile_money_volume_mensuel_xof,
    mm_donnee_estimee (toujours True -- marqueur d'auditabilite)
    """
    colonnes_requises = {"customer_id", "segment", "mobile_money_linked"}
    manquantes = colonnes_requises - set(df_customers.columns)
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans df_customers : {manquantes}")

    rng = np.random.default_rng(seed)
    n = len(df_customers)

    # Operateur tire selon les parts de marche ARTCI -- un seul tirage vectorise
    # Provider drawn per ARTCI market shares -- one vectorized draw
    providers = rng.choice(
        list(MM_PARTS_MARCHE.keys()), size=n, p=list(MM_PARTS_MARCHE.values())
    )

    # Volume tire segment par segment (loi normale tronquee a 0)
    # Volume drawn segment by segment (normal law, truncated at 0)
    volumes = np.zeros(n)
    for segment, (mu, sigma) in MM_VOLUME_PARAMS_PAR_SEGMENT.items():
        masque = (df_customers["segment"] == segment).to_numpy()
        volumes[masque] = rng.normal(mu, sigma, size=masque.sum())
    volumes = np.clip(volumes, 0, None)
    volumes = (np.round(volumes / 1000) * 1000).astype(int)  # arrondi au millier XOF pres

    df_mm = pd.DataFrame(
        {
            "customer_id": df_customers["customer_id"].to_numpy(),
            "mobile_money_provider": providers,
            "mobile_money_volume_mensuel_xof": volumes,
        }
    )

    # PIEGE CLASSIQUE A EVITER : oublier de neutraliser les clients non-lies.
    # Sans cette etape, un client mobile_money_linked=False se retrouverait
    # avec un operateur et un volume fictifs -- incoherence detectable par
    # n'importe quel auditeur data et destructrice de confiance.
    # CLASSIC PITFALL: forgetting to neutralize non-linked customers.
    masque_non_lie = ~df_customers["mobile_money_linked"].to_numpy()
    df_mm.loc[masque_non_lie, "mobile_money_provider"] = None
    df_mm.loc[masque_non_lie, "mobile_money_volume_mensuel_xof"] = 0

    # Marqueur d'auditabilite : cette colonne est estimee, jamais mesuree
    # Auditability marker: this column is estimated, never measured
    df_mm["mm_donnee_estimee"] = True

    log_event(
        logger, "INFO", "ENRICHMENT", "MOBILE_MONEY",
        "donnees Mobile Money generees",
        {"n_clients": n, "n_lies": int((~masque_non_lie).sum()), "seed": seed},
    )
    return df_mm


def valider_distribution_mobile_money(df_mm: pd.DataFrame, df_customers: pd.DataFrame) -> pd.DataFrame:
    """
    Verifie, PAR SEGMENT, que l'echantillon genere est bien conforme a la loi
    normale (mu, sigma) qui a servi a le generer.
    Checks, PER SEGMENT, that the generated sample matches the normal law
    (mu, sigma) that was used to generate it.

    # NUANCE IMPORTANTE A NE JAMAIS OMETTRE :
    # Il n'existe AUCUNE distribution reelle de volume Mobile Money dans
    # les donnees source -- c'est justement pourquoi on la genere. Ce
    # KS-test ne prouve donc PAS un "realisme" par rapport au monde reel.
    # Il verifie seulement que le generateur produit bien ce qui a ete
    # specifie (non-regression d'implementation), pas une verite terrain.
    # Presenter ce test comme une "validation contre la realite" a un
    # recruteur serait trompeur -- toujours nommer cette limite.
    #
    # H0 du KS-test : l'echantillon genere provient de la loi N(mu, sigma)
    # specifiee. p-value > 0.05 -> on ne rejette pas H0 -> generateur correct.
    """
    df = df_mm.merge(df_customers[["customer_id", "segment"]], on="customer_id")
    resultats = []
    for segment, (mu, sigma) in MM_VOLUME_PARAMS_PAR_SEGMENT.items():
        echantillon = df.loc[
            (df["segment"] == segment) & (df["mobile_money_volume_mensuel_xof"] > 0),
            "mobile_money_volume_mensuel_xof",
        ]
        if len(echantillon) < 2:
            continue
        stat, p_value = kstest(echantillon, norm(loc=mu, scale=sigma).cdf)
        resultats.append(
            {
                "segment": segment,
                "n": len(echantillon),
                "mu_cible": mu,
                "sigma_cible": sigma,
                "moyenne_obs": round(echantillon.mean(), 0),
                "ks_stat": round(stat, 4),
                "p_value": round(p_value, 4),
                "conforme": p_value > 0.05,
            }
        )
    return pd.DataFrame(resultats)


# Score bureau moyen (mu, sigma) par risk_band -- echelle 300-850 (FICO adapte UEMOA)
# Average bureau score (mu, sigma) by risk_band -- 300-850 scale (FICO adapted for UEMOA)
BUREAU_SCORE_PARAMS_PAR_RISK_BAND = {
    "Low": (680, 60),
    "Medium": (580, 70),
    "High": (450, 80),
}
BUREAU_SCORE_MIN = 300
BUREAU_SCORE_MAX = 850


@tracer("ENRICHMENT", "CREDIT_BUREAU", logger)
def generate_credit_bureau_data(df_customers: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """
    Genere un score bureau de credit synthetique par client, coherent avec risk_band.
    Generates a synthetic credit bureau score per customer, consistent with risk_band.

    # CONCEPT : Proxy de solvabilite (creditworthiness proxy)
    # risk_band (Low/Medium/High) est deja calcule en interne par dataBank,
    # mais c'est une categorie grossiere a 3 valeurs. Un score bureau continu
    # (300-850) est ce qu'un bureau de credit EXTERNE et INDEPENDANT
    # (CreditInfo CI en Cote d'Ivoire) fournirait -- une mesure plus fine.
    # Analogie bancaire : risk_band est le "voyant rouge/orange/vert" du
    # tableau de bord, bureau_score est la jauge precise en dessous.
    #
    # POURQUOI CONDITIONNER SUR risk_band ET NON L'INVERSE :
    # risk_band est deja dans la source de verite (stg_customers) et n'est
    # JAMAIS recalcule en aval (regle du projet). On genere donc le score
    # bureau EN FONCTION du risk_band existant, pas l'inverse -- sinon on
    # introduirait une incoherence entre deux colonnes censees converger.
    #
    # IMPACT BUSINESS : permet d'affiner les seuils d'octroi de credit et
    # de detecter les clients "Medium" proches de "High" (score bas dans
    # leur bande) avant qu'ils ne basculent officiellement en risk_band=High.
    #
    # LIMITE : en production, ce score viendrait d'un appel API CreditInfo
    # CI (payant, soumis au consentement RGPD/loi CI sur les donnees
    # personnelles). Ici il est deduit de risk_band, donc il ne peut PAS
    # etre utilise comme une variable independante de validation du risque
    # -- ce serait une fuite circulaire (voir Data Leakage, Etape 3 ML).

    Parametres / Parameters
    ----------
    df_customers : DataFrame avec customer_id, risk_band
    seed : graine aleatoire -- reproductibilite (audit)

    Retourne / Returns
    -------
    DataFrame avec : customer_id, bureau_score, bureau_donnee_estimee
    """
    colonnes_requises = {"customer_id", "risk_band"}
    manquantes = colonnes_requises - set(df_customers.columns)
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans df_customers : {manquantes}")

    rng = np.random.default_rng(seed)
    n = len(df_customers)

    scores = np.zeros(n)
    for risk_band, (mu, sigma) in BUREAU_SCORE_PARAMS_PAR_RISK_BAND.items():
        masque = (df_customers["risk_band"] == risk_band).to_numpy()
        scores[masque] = rng.normal(mu, sigma, size=masque.sum())

    # PIEGE CLASSIQUE A EVITER : ne pas tronquer -> des scores hors echelle
    # (ex : 920 ou 180) qui n'existent pas dans un systeme FICO/UEMOA reel
    # et que tout systeme aval (dashboard, regles de credit) rejetterait.
    # CLASSIC PITFALL: not clipping -> out-of-scale scores that no real
    # FICO/UEMOA system would produce.
    scores = np.clip(scores, BUREAU_SCORE_MIN, BUREAU_SCORE_MAX).round().astype(int)

    df_bureau = pd.DataFrame(
        {
            "customer_id": df_customers["customer_id"].to_numpy(),
            "bureau_score": scores,
            "bureau_donnee_estimee": True,
        }
    )

    log_event(
        logger, "INFO", "ENRICHMENT", "CREDIT_BUREAU",
        "scores bureau generes", {"n_clients": n, "seed": seed},
    )
    return df_bureau


def valider_credit_bureau(df_bureau: pd.DataFrame, df_customers: pd.DataFrame) -> pd.DataFrame:
    """
    Deux controles distincts, volontairement separes :
    Two distinct checks, deliberately kept separate:

    1) KS-test par risk_band : verifie que le generateur respecte les lois
       specifiees (non-regression d'implementation -- meme nuance qu'en
       Mobile Money : pas une preuve de realisme terrain).
    2) Monotonie Low > Medium > High : verifie une COHERENCE INTERNE reelle
       entre deux colonnes du dataset -- celui-ci a un vrai sens metier,
       car un score bureau qui ne respecte pas l'ordre du risk_band serait
       une incoherence detectable et disqualifiante pour un score de credit.
    """
    df = df_bureau.merge(df_customers[["customer_id", "risk_band"]], on="customer_id")

    resultats_ks = []
    for risk_band, (mu, sigma) in BUREAU_SCORE_PARAMS_PAR_RISK_BAND.items():
        echantillon = df.loc[df["risk_band"] == risk_band, "bureau_score"]
        if len(echantillon) < 2:
            continue
        stat, p_value = kstest(echantillon, norm(loc=mu, scale=sigma).cdf)
        resultats_ks.append(
            {
                "risk_band": risk_band,
                "n": len(echantillon),
                "mu_cible": mu,
                "moyenne_obs": round(echantillon.mean(), 0),
                "ks_stat": round(stat, 4),
                "p_value": round(p_value, 4),
                "conforme": p_value > 0.05,
            }
        )
    rapport_ks = pd.DataFrame(resultats_ks)

    moyennes = df.groupby("risk_band")["bureau_score"].mean()
    monotone = moyennes.get("Low", 0) > moyennes.get("Medium", 0) > moyennes.get("High", 0)
    log_event(
        logger, "INFO", "ENRICHMENT", "CREDIT_BUREAU",
        "controle monotonie Low > Medium > High",
        {"moyennes": moyennes.round(1).to_dict(), "monotone": bool(monotone)},
    )
    return rapport_ks


# Parametres de la formule NBI -- standard bancaire simplifie UEMOA
# NBI formula parameters -- simplified UEMOA banking standard
NBI_TAUX_MARGE_SOLDE = 0.035          # marge nette sur les soldes geres (3.5%/an)
NBI_COMMISSION_PAR_TXN_XOF = 500      # commission moyenne par transaction
NBI_FRAIS_TENUE_COMPTE_XOF = 15_000   # frais de tenue de compte par produit detenu, par an
NBI_FENETRE_HISTORIQUE_JOURS = 699    # etendue reelle de l'historique transactions.csv


@tracer("ENRICHMENT", "PROFITABILITY", logger)
def generate_profitability_data(
    df_customers: pd.DataFrame,
    df_accounts: pd.DataFrame,
    df_transactions: pd.DataFrame,
    df_cards: pd.DataFrame,
    df_loans: pd.DataFrame,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Calcule le NBI (Net Banking Income) estime par client.
    Computes estimated NBI (Net Banking Income) per customer.

    # CONCEPT : NBI (Net Banking Income / PNB en francais -- Produit Net Bancaire)
    # C'est la contribution nette d'un client aux revenus de la banque :
    # marge sur les soldes qu'il detient + commissions sur ses transactions
    # + frais de tenue de compte sur les produits qu'il possede.
    # Analogie bancaire : deux clients avec le meme solde peuvent avoir un
    # NBI tres different si l'un transacte beaucoup (donc paie plus de
    # commissions) et l'autre non -- le NBI capture la VALEUR reelle, pas
    # juste la taille du portefeuille.
    #
    # POURQUOI CETTE VARIABLE EST BLOQUANTE POUR LA RETENTION :
    # Sans NBI, un plan de retention traiterait un client qui coute plus
    # qu'il ne rapporte de la meme facon qu'un client tres profitable.
    # Retenir le premier detruit de la valeur ; retenir le second en cree.
    # Le NBI permet de prioriser les actions de retention par impact reel.
    #
    # NOTE SUR LE PARAMETRE seed : contrairement a Mobile Money et Credit
    # Bureau, cette fonction est ENTIEREMENT DETERMINISTE -- elle applique
    # une formule a des donnees reelles (soldes, transactions), elle ne
    # simule rien. Le parametre seed est conserve pour une signature
    # coherente avec les 2 autres fonctions d'enrichissement, mais n'a
    # aucun effet ici. C'est volontaire : une formule financiere ne doit
    # jamais dependre d'un hasard, sous peine de ne plus etre auditable.
    #
    # ALTERNATIVE NON RETENUE : simuler le NBI directement par une loi
    # normale par segment (comme Mobile Money) a ete ecarte car on POSSEDE
    # deja les vraies donnees necessaires (soldes, transactions reelles
    # des 140 clients) -- les simuler aurait ete une perte d'information
    # inutile et aurait rendu le chiffre moins credible face a un auditeur.
    #
    # LIMITE : formule simplifiee. En production, le NBI inclut les marges
    # de change, les commissions de service (SMS, virements internationaux),
    # et les produits d'assurance/epargne. Ce chiffre est indicatif, pas
    # un NBI comptable audite.

    Parametres / Parameters
    ----------
    df_customers : DataFrame avec customer_id, segment
    df_accounts : DataFrame bronze avec customer_id, avg_balance_90d_xof
    df_transactions : DataFrame bronze avec customer_id, txn_id (pour compter)
    df_cards, df_loans : DataFrames bronze -- necessaires pour que
        nb_produits_total reflete TOUS les produits detenus (compte + carte
        + credit), sinon un client avec 1 compte + 2 cartes + 1 pret serait
        compte comme n'ayant qu'1 seul produit -> NBI sous-estime.
    seed : conserve pour coherence de signature, non utilise (voir note ci-dessus)

    Retourne / Returns
    -------
    DataFrame avec : customer_id, solde_moyen_90j_xof, nb_txn_annuel_estime,
    nb_produits_total, nbi_estime_xof, nbi_donnee_estimee
    """
    del seed  # non utilise -- formule deterministe, voir docstring

    # Solde gere : somme du solde moyen 90j sur tous les comptes du client
    # Managed balance: sum of the 90-day average balance across all customer accounts
    solde = df_accounts.groupby("customer_id")["avg_balance_90d_xof"].sum()
    nb_comptes = df_accounts.groupby("customer_id")["account_id"].count()
    nb_cartes = df_cards.groupby("customer_id")["card_id"].count()
    nb_prets = df_loans.groupby("customer_id")["loan_id"].count()

    # Volume transactionnel annualise : le fichier source couvre ~699 jours,
    # pas exactement 1 an -- on annualise pour ne pas sous-estimer le NBI
    # des clients recents ou sur-estimer celui des clients anciens.
    # Annualized transaction volume: source file spans ~699 days, not
    # exactly 1 year -- we annualize to avoid under/over-estimating NBI.
    nb_txn_periode = df_transactions.groupby("customer_id")["txn_id"].count()
    nb_txn_annuel = nb_txn_periode * (365 / NBI_FENETRE_HISTORIQUE_JOURS)

    df = df_customers[["customer_id", "segment"]].copy()
    df["solde_moyen_90j_xof"] = df["customer_id"].map(solde).fillna(0)
    df["nb_txn_annuel_estime"] = df["customer_id"].map(nb_txn_annuel).fillna(0).round(1)
    df["nb_produits_total"] = (
        df["customer_id"].map(nb_comptes).fillna(0)
        + df["customer_id"].map(nb_cartes).fillna(0)
        + df["customer_id"].map(nb_prets).fillna(0)
    )

    df["nbi_estime_xof"] = (
        df["solde_moyen_90j_xof"] * NBI_TAUX_MARGE_SOLDE
        + df["nb_txn_annuel_estime"] * NBI_COMMISSION_PAR_TXN_XOF
        + df["nb_produits_total"] * NBI_FRAIS_TENUE_COMPTE_XOF
    ).round(0)
    df["nbi_donnee_estimee"] = True

    log_event(
        logger, "INFO", "ENRICHMENT", "PROFITABILITY",
        "NBI estime calcule", {"n_clients": len(df), "nbi_moyen_xof": round(df["nbi_estime_xof"].mean(), 0)},
    )
    return df


if __name__ == "__main__":
    ENRICHED_DIR.mkdir(parents=True, exist_ok=True)

    df_customers = pd.read_csv(BRONZE_DIR / "customers.csv")
    df_mm = generate_mobile_money_data(df_customers, seed=42)

    sortie = ENRICHED_DIR / "mobile_money_enriched.csv"
    df_mm.to_csv(sortie, index=False)

    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 160)

    print(f"\n--- Fichier ecrit : {sortie} ---")
    print(f"Shape : {df_mm.shape}")

    print("\n--- describe() global ---")
    print(df_mm.describe(include="all"))

    print("\n--- describe() volume, clients LIES uniquement ---")
    masque_lies = df_mm["mobile_money_volume_mensuel_xof"] > 0
    print(df_mm.loc[masque_lies, "mobile_money_volume_mensuel_xof"].describe())

    print("\n--- Repartition operateurs (clients lies) ---")
    print(df_mm["mobile_money_provider"].value_counts(normalize=True).round(3))

    print("\n--- KS-test par segment (conformite generateur vs specification) ---")
    rapport_ks = valider_distribution_mobile_money(df_mm, df_customers)
    print(rapport_ks.to_string(index=False))

    # -----------------------------------------------------------------
    # 0b -- Credit bureau
    # -----------------------------------------------------------------
    df_bureau = generate_credit_bureau_data(df_customers, seed=42)

    sortie_bureau = ENRICHED_DIR / "credit_bureau_enriched.csv"
    df_bureau.to_csv(sortie_bureau, index=False)

    print("\n\n=== CREDIT BUREAU ===")
    print(f"--- Fichier ecrit : {sortie_bureau} ---")
    print(f"Shape : {df_bureau.shape}")

    print("\n--- describe() bureau_score ---")
    print(df_bureau["bureau_score"].describe())

    print("\n--- Moyenne bureau_score par risk_band (doit etre Low > Medium > High) ---")
    df_bureau_rb = df_bureau.merge(df_customers[["customer_id", "risk_band"]], on="customer_id")
    print(df_bureau_rb.groupby("risk_band")["bureau_score"].agg(["count", "mean", "std"]).round(1))

    print("\n--- Correlation bureau_score vs risk_band (encode ordinal Low=0/Medium=1/High=2) ---")
    ordre = {"Low": 0, "Medium": 1, "High": 2}
    correlation = df_bureau_rb["risk_band"].map(ordre).corr(df_bureau_rb["bureau_score"])
    print(f"Correlation de Pearson (attendue negative, forte) : {correlation:.3f}")

    print("\n--- KS-test par risk_band (conformite generateur vs specification) ---")
    rapport_ks_bureau = valider_credit_bureau(df_bureau, df_customers)
    print(rapport_ks_bureau.to_string(index=False))

    # -----------------------------------------------------------------
    # 0c -- Profitabilite (NBI)
    # -----------------------------------------------------------------
    df_accounts = pd.read_csv(BRONZE_DIR / "accounts.csv")
    df_transactions = pd.read_csv(BRONZE_DIR / "transactions.csv")
    df_cards = pd.read_csv(BRONZE_DIR / "cards.csv")
    df_loans = pd.read_csv(BRONZE_DIR / "loans.csv")

    df_profit = generate_profitability_data(
        df_customers, df_accounts, df_transactions, df_cards, df_loans, seed=42
    )

    sortie_profit = ENRICHED_DIR / "customer_profitability.csv"
    df_profit.to_csv(sortie_profit, index=False)

    print("\n\n=== PROFITABILITE (NBI) ===")
    print(f"--- Fichier ecrit : {sortie_profit} ---")
    print(f"Shape : {df_profit.shape}")

    print("\n--- describe() nbi_estime_xof ---")
    print(df_profit["nbi_estime_xof"].describe().round(0))

    print("\n--- NBI moyen par segment (attendu : Premier > Affluent > Mass/Youth) ---")
    nbi_par_segment = df_profit.groupby("segment")["nbi_estime_xof"].agg(["count", "mean", "median"])
    print(nbi_par_segment.round(0).sort_values("mean", ascending=False))

    print("\n--- Part du NBI total detenue par segment ---")
    nbi_total = df_profit["nbi_estime_xof"].sum()
    part = (df_profit.groupby("segment")["nbi_estime_xof"].sum() / nbi_total * 100).round(1)
    print(part.sort_values(ascending=False))
