"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Serveur MCP (Model Context Protocol) -- expose customer_360 a un
assistant IA compatible MCP via 5 tools en lecture seule.

# CONCEPT : MCP (Model Context Protocol)
# Cree par Anthropic en 2024. Protocole standard qui permet a un
# assistant IA de se connecter a des sources de donnees de facon
# structuree. Analogie bancaire : c'est une prise universelle -- au lieu
# de cabler chaque assistant IA a chaque base de donnees manuellement (un
# connecteur par paire outil x source), on cree UN serveur MCP par
# source, et n'importe quel client MCP (Claude, un CRM, un chatbot
# interne) peut l'interroger de facon standardisee.
#
# POURQUOI C'EST UN DIFFERENCIATEUR SENIOR :
# Tres peu de candidats Analytics Engineer implementent un serveur MCP --
# c'est un signal de maitrise de l'ecosysteme IA moderne, pas juste de la
# manipulation de donnees.
#
# ARCHITECTURE RETENUE : transport stdio (le plus simple a demontrer en
# local -- le client MCP lance ce script comme sous-processus et
# communique par stdin/stdout).
# ALTERNATIVE ECARTEE : transport HTTP/SSE (necessaire pour un deploiement
# cloud partage entre plusieurs utilisateurs) -- ecarte ici car hors
# scope d'une demo locale, et ajoute de la complexite (auth, CORS,
# gestion de sessions) sans benefice pour ce livrable.
#
# SECURITE : DuckDB ouvert en read_only=True sur TOUTE connexion de ce
# module. Le serveur MCP NE MODIFIE JAMAIS les donnees -- contrainte non
# negociable en contexte bancaire (un assistant IA connecte a des
# donnees de production ne doit jamais pouvoir ecrire).
"""

import duckdb
from mcp.server.fastmcp import FastMCP

from config import DUCKDB_PATH

mcp = FastMCP(
    name="databank-customer360",
    instructions=(
        "Serveur MCP en lecture seule sur le portefeuille client dataBank CI "
        "(customer_360, 540 clients : 140 reels + 400 synthetiques). "
        "Utilise ces outils pour repondre a des questions sur le risque de "
        "depart, les opportunites commerciales, les KPIs de portefeuille et "
        "les reclamations. Precise toujours si un resultat inclut des "
        "clients synthetiques (champ is_synthetic)."
    ),
)


def _connexion():
    # TOUJOURS read_only=True -- voir la note SECURITE en tete de module
    return duckdb.connect(str(DUCKDB_PATH), read_only=True)


def _motif_churn(row: dict) -> str:
    # Traduit les 4 criteres bruts de churn_flag (customer_360.sql, Etape 1)
    # en un motif lisible -- evite qu'un utilisateur du MCP doive relire le
    # SQL pour comprendre pourquoi un client est signale.
    motifs = []
    if row.get("recence_jours") is not None and row["recence_jours"] > 60:
        motifs.append(f"inactif depuis {row['recence_jours']}j")
    if row.get("nb_reclamations_ouvertes", 0) >= 2:
        motifs.append(f"{row['nb_reclamations_ouvertes']} reclamations ouvertes")
    if row.get("tendance_3m") == "BAISSE" and (row.get("recence_jours") or 0) > 30:
        motifs.append("activite en baisse")
    if (
        row.get("score_digital") == 0
        and (row.get("anciennete_jours") or 0) > 365
        and (row.get("nb_txn_90j") or 0) < 5
    ):
        motifs.append("hibernation digitale")
    return " ; ".join(motifs) if motifs else "signal faible"


# =====================================================================
# TOOL 1 : get_at_risk_customers
# Question demo : "Which high-value customers are at risk?"
# =====================================================================
@mcp.tool()
def get_at_risk_customers(segment: str = "all", limit: int = 10) -> list[dict]:
    """
    Liste les clients a risque de depart (churn_flag=True), classes par
    NBI decroissant (les plus rentables a risque en premier).

    Args:
        segment: "Mass", "Affluent", "Premier", "Youth" ou "all".
        limit: nombre maximum de clients retournes.

    Returns:
        Liste de dicts : customer_id, full_name, segment, city,
        is_high_value_at_risk, motif, nbi_estime_xof, solde_total_xof,
        action_recommandee, is_synthetic.
    """
    con = _connexion()
    try:
        filtre_segment = "" if segment == "all" else "and segment = ?"
        params = [] if segment == "all" else [segment]
        df = con.execute(
            f"""
            select customer_id, full_name, segment, city, is_high_value_at_risk,
                   recence_jours, nb_reclamations_ouvertes, tendance_3m, score_digital,
                   anciennete_jours, nb_txn_90j, nbi_estime_xof, solde_total_xof, is_synthetic
            from main_marts.customer_360
            where churn_flag {filtre_segment}
            order by nbi_estime_xof desc nulls last
            limit {int(limit)}
            """,
            params,
        ).df()
    finally:
        con.close()

    resultats = []
    for _, row in df.iterrows():
        r = row.to_dict()
        action = (
            "Contact conseiller senior sous 48h (client haute valeur)"
            if r["is_high_value_at_risk"]
            else "Appel proactif de retention"
        )
        resultats.append(
            {
                "customer_id": r["customer_id"], "full_name": r["full_name"], "segment": r["segment"],
                "city": r["city"], "is_high_value_at_risk": bool(r["is_high_value_at_risk"]),
                "motif": _motif_churn(r), "nbi_estime_xof": r["nbi_estime_xof"],
                "solde_total_xof": r["solde_total_xof"], "action_recommandee": action,
                "is_synthetic": bool(r["is_synthetic"]),
            }
        )
    return resultats


# =====================================================================
# TOOL 2 : get_customer_profile
# Question demo : "Tell me about customer C0042"
# =====================================================================
@mcp.tool()
def get_customer_profile(customer_id: str) -> dict:
    """
    Fiche complete d'un client (toutes les colonnes customer_360).

    Args:
        customer_id: identifiant client (ex : "C0042").

    Returns:
        Dict avec le profil complet, ou {"erreur": ...} si non trouve.
    """
    con = _connexion()
    try:
        df = con.execute(
            "select * from main_marts.customer_360 where customer_id = ?", [customer_id]
        ).df()
    finally:
        con.close()

    if df.empty:
        return {"erreur": f"customer_id {customer_id!r} introuvable dans customer_360"}

    profil = df.iloc[0].to_dict()
    # Conversion des types non JSON-serialisables (Timestamp, date, numpy)
    for cle, valeur in profil.items():
        if hasattr(valeur, "isoformat"):
            profil[cle] = valeur.isoformat()
        elif hasattr(valeur, "item"):
            profil[cle] = valeur.item()
    return profil


# =====================================================================
# TOOL 3 : get_cross_sell_candidates
# Question demo : "Who should we target for card upgrade?"
# =====================================================================
@mcp.tool()
def get_cross_sell_candidates(offer_type: str = "all", limit: int = 10) -> list[dict]:
    """
    Liste les candidats a une action commerciale, par type d'offre.

    Args:
        offer_type: "credit" (CROSS_SELL_PRIME_TARGET), "card" (0 carte
            active), "digital" (DIGITALLY_DORMANT_SALARY), "salary"
            (SALARY_UPSELL_OPPORTUNITY), ou "all".
        limit: nombre maximum de clients retournes.

    Returns:
        Liste de dicts : customer_id, full_name, segment, offre_ciblee,
        justification, nbi_estime_xof, is_synthetic.
    """
    condition_par_type = {
        "credit": ("is_cross_sell_prime_target", "Pret personnel / epargne premium"),
        "card": ("nb_cartes_actives = 0", "Carte bancaire"),
        "digital": ("is_digitally_dormant_salary", "Activation mobile app / internet banking"),
        "salary": ("is_salary_upsell_opportunity", "Domiciliation salaire"),
    }

    con = _connexion()
    try:
        if offer_type == "all":
            clauses = " or ".join(f"({c})" for c, _ in condition_par_type.values())
            where_sql = clauses
        elif offer_type in condition_par_type:
            where_sql = condition_par_type[offer_type][0]
        else:
            return [{"erreur": f"offer_type {offer_type!r} inconnu (credit/card/digital/salary/all)"}]

        df = con.execute(
            f"""
            select customer_id, full_name, segment, nb_cartes_actives, is_cross_sell_prime_target,
                   is_digitally_dormant_salary, is_salary_upsell_opportunity, nbi_estime_xof, is_synthetic
            from main_marts.customer_360
            where not churn_flag and ({where_sql})
            order by nbi_estime_xof desc nulls last
            limit {int(limit)}
            """
        ).df()
    finally:
        con.close()

    resultats = []
    for _, row in df.iterrows():
        r = row.to_dict()
        offres = []
        if r["is_cross_sell_prime_target"]:
            offres.append("Pret personnel / epargne premium")
        if r["nb_cartes_actives"] == 0:
            offres.append("Carte bancaire")
        if r["is_digitally_dormant_salary"]:
            offres.append("Activation mobile app / internet banking")
        if r["is_salary_upsell_opportunity"]:
            offres.append("Domiciliation salaire")
        resultats.append(
            {
                "customer_id": r["customer_id"], "full_name": r["full_name"], "segment": r["segment"],
                "offres_ciblees": offres, "nbi_estime_xof": r["nbi_estime_xof"],
                "is_synthetic": bool(r["is_synthetic"]),
            }
        )
    return resultats


# =====================================================================
# TOOL 4 : get_portfolio_kpis
# Question demo : "What is the churn rate for Premier customers?"
# =====================================================================
@mcp.tool()
def get_portfolio_kpis(segment: str = "all") -> dict:
    """
    KPIs agreges du portefeuille -- TOUJOURS calcules sur les clients
    REELS uniquement (is_synthetic=False), coherent avec
    models/semantic/semantic_kpis.yml.

    Args:
        segment: "Mass", "Affluent", "Premier", "Youth" ou "all".

    Returns:
        Dict : nb_clients, taux_churn_pct, taux_delinquance_pct,
        nbi_total_xof, nb_high_value_at_risk, score_digital_moyen.
    """
    con = _connexion()
    try:
        filtre_segment = "" if segment == "all" else "and segment = ?"
        params = [] if segment == "all" else [segment]
        df = con.execute(
            f"""
            select
                count(*) as nb_clients,
                round(100.0 * sum(case when churn_flag then 1 else 0 end) / count(*), 1) as taux_churn_pct,
                round(100.0 * sum(case when flag_risque_delinquance then 1 else 0 end) / count(*), 1)
                    as taux_delinquance_pct,
                round(sum(nbi_estime_xof), 0) as nbi_total_xof,
                sum(case when is_high_value_at_risk then 1 else 0 end) as nb_high_value_at_risk,
                round(avg(score_digital), 1) as score_digital_moyen
            from main_marts.customer_360
            where not is_synthetic {filtre_segment}
            """,
            params,
        ).df()
    finally:
        con.close()

    if df.empty or df.iloc[0]["nb_clients"] == 0:
        return {"erreur": f"aucun client reel pour segment={segment!r}"}
    return df.iloc[0].to_dict()


# =====================================================================
# TOOL 5 : get_complaint_analysis
# Question demo : "What complaints are common among digitally dormant customers?"
# =====================================================================
@mcp.tool()
def get_complaint_analysis(category: str = "all") -> dict:
    """
    Analyse des reclamations par categorie, avec repartition specifique
    chez les clients DIGITALLY_DORMANT_SALARY (classe ontologique, Etape 3).

    Args:
        category: categorie de reclamation (ex : "ATM issue", "Transfer
            delay") ou "all".

    Returns:
        Dict : repartition_globale (par categorie), repartition_dormants
        (meme repartition, filtree aux clients is_digitally_dormant_salary=True).
    """
    con = _connexion()
    try:
        filtre_categorie = "" if category == "all" else "and cp.category = ?"
        params = [] if category == "all" else [category]

        globale = con.execute(
            f"""
            select cp.category, count(*) as nb_reclamations,
                   round(100.0 * sum(case when cp.status = 'Open' then 1 else 0 end) / count(*), 1)
                       as taux_ouvertes_pct
            from main_staging.stg_complaints cp
            join main_marts.customer_360 c on c.customer_id = cp.customer_id
            where not c.is_synthetic {filtre_categorie}
            group by cp.category
            order by nb_reclamations desc
            """,
            params,
        ).df()

        dormants = con.execute(
            f"""
            select cp.category, count(*) as nb_reclamations
            from main_staging.stg_complaints cp
            join main_marts.customer_360 c on c.customer_id = cp.customer_id
            where not c.is_synthetic and c.is_digitally_dormant_salary {filtre_categorie}
            group by cp.category
            order by nb_reclamations desc
            """,
            params,
        ).df()
    finally:
        con.close()

    return {
        "repartition_globale": globale.to_dict(orient="records"),
        "repartition_clients_digitalement_dormants": dormants.to_dict(orient="records"),
        "note": (
            "Population reelle uniquement (is_synthetic=False) -- les reclamations "
            "synthetiques ne sont pas des faits observes, voir docs/synthetic_data_rationale.md"
        ),
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
