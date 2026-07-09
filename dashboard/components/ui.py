"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Composants UI partages par toutes les pages : i18n (FR/EN), cartes
KPI/alerte, signature, et acces aux donnees Gold (DuckDB) + etat du
pipeline.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import streamlit as st

_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _DASHBOARD_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from config import APP_LANG_DEFAULT, DUCKDB_PATH, PIPELINE_STATE_FILE  # noqa: E402

I18N_DIR = _DASHBOARD_DIR / "i18n"
LANGUES_DISPONIBLES = ["fr", "en"]
NOMS_LANGUES = {"fr": "Francais", "en": "English"}


# ------------------------------------------------------------------
# i18n
# ------------------------------------------------------------------
@st.cache_data
def _charger_traductions(langue):
    chemin = I18N_DIR / f"{langue}.json"
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def init_langue(defaut=None):
    if "langue" not in st.session_state:
        st.session_state["langue"] = defaut or APP_LANG_DEFAULT


def selecteur_langue():
    init_langue()
    st.sidebar.selectbox(
        t("common.language_label"),
        LANGUES_DISPONIBLES,
        format_func=lambda code: NOMS_LANGUES[code],
        key="langue",
    )


def t(cle, **kwargs):
    """Traduit une cle vers la langue courante (session_state['langue'], defaut fr)."""
    langue = st.session_state.get("langue", "fr")
    traductions = _charger_traductions(langue)
    texte = traductions.get(cle, cle)
    return texte.format(**kwargs) if kwargs else texte


# ------------------------------------------------------------------
# Couche semantique -- traduit les noms techniques de colonnes en
# libelles metier lisibles par un utilisateur banque, jamais en jargon
# data (colonnes SQL, noms de variables) directement a l'ecran.
# Semantic layer -- translates technical column names into business
# labels a bank user can read, never raw data jargon (SQL column
# names, variable names) shown directly on screen.
# ------------------------------------------------------------------
LABELS = {
    "nb_clients": "Nombre de clients",
    "churn_flag": "Risque de départ",
    "churn_score_ml": "Score de risque de départ (IA)",
    "score_digital": "Score d adoption digitale",
    "risk_band": "Niveau de risque crédit",
    "Low": "Faible",
    "Medium": "Modéré",
    "High": "Élevé",
    "solde_total_xof": "Solde total (FCFA)",
    "avg_balance_90d_xof": "Solde moyen 90 jours (FCFA)",
    "recence_jours": "Jours depuis dernière transaction",
    "flag_risque_delinquance": "Risque de délinquance",
    "next_best_action": "Action recommandée",
    "nb_produits_total": "Nombre de produits détenus",
    "salary_domiciled": "Salaire domicilié",
    "anciennete_jours": "Ancienneté (jours)",
    "nb_reclamations_ouvertes": "Réclamations en cours",
    "score_risque": "Score de risque global",
    "canal_majoritaire": "Canal bancaire principal",
    "mobile_app_active": "Application mobile activée",
    "auc_cv": "Performance du modèle (AUC)",
    "run_id": "Identifiant d exécution",
    "Positive": "Positif",
    "Neutral": "Neutre",
    "Negative": "Négatif",
    "monthly_income_xof": "Revenu mensuel (FCFA)",
    "nb_txn_internationales": "Transactions internationales",
    "montant_entrant_xof": "Montant entrant (FCFA)",
    "montant_sortant_xof": "Montant sortant (FCFA)",
    "nb_canaux_digitaux_actifs": "Nombre de canaux digitaux actifs",
    "nb_transactions": "Nombre de transactions",
    "mobile_money_linked": "Mobile money lié",
    "nb_interactions": "Nombre d interactions",
    "nb_cartes": "Nombre de cartes",
    "nb_prets": "Nombre de prêts",
    "dpd_max": "Retard de paiement maximum (jours)",
}

# Prefixes de colonnes one-hot (categorielles encodees par ml/data.py) --
# permet de traduire "segment_Mass" en "Segment : Mass" a la volee.
# One-hot column prefixes (categoricals encoded by ml/data.py) -- lets us
# translate "segment_Mass" into "Segment : Mass" on the fly.
_PREFIXES_CATEGORIELS = {
    "segment": "Segment", "occupation": "Métier", "kyc_level": "Niveau KYC",
    "risk_band": "Niveau de risque", "marital_status": "Statut marital",
    "preferred_channel": "Canal préféré", "branch_type": "Type d agence", "gender": "Genre",
}

_MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def libelle(cle):
    # Traduit une cle technique en libelle metier (retombe sur la cle si absente)
    # Translates a technical key into a business label (falls back to the key)
    return LABELS.get(cle, cle)


def libelle_feature(nom_technique):
    # Traduit un nom de feature ML (y compris les colonnes one-hot, ex:
    # "segment_Mass") en libelle metier lisible.
    # Translates an ML feature name (including one-hot columns, e.g.
    # "segment_Mass") into a readable business label.
    if nom_technique in LABELS:
        return LABELS[nom_technique]
    for prefixe, libelle_prefixe in _PREFIXES_CATEGORIELS.items():
        if nom_technique.startswith(f"{prefixe}_"):
            valeur = nom_technique[len(prefixe) + 1:]
            return f"{libelle_prefixe} : {valeur}"
    return nom_technique


def formatter_montant(valeur: float) -> str:
    # Formate un montant en FCFA avec separateurs d espaces
    # Formats an amount in FCFA with space separators
    return f"{valeur:,.0f}".replace(",", " ") + " FCFA"


def formatter_pourcentage(valeur: float, decimales: int = 1) -> str:
    # Formate un pourcentage a la francaise (virgule decimale)
    # Formats a percentage the French way (decimal comma)
    # Exemple : 6.4286 -> "6,4 %"
    return f"{valeur:.{decimales}f}".replace(".", ",") + " %"


def formatter_date(iso_str: str) -> str:
    # Convertit une date ISO en format long francais
    # Converts an ISO date to long French format
    # Exemple : "2026-07-08T21:34:23" -> "8 juillet 2026 a 21h34"
    date = datetime.fromisoformat(iso_str)
    mois = _MOIS_FR[date.month - 1]
    return f"{date.day} {mois} {date.year} à {date.hour:02d}h{date.minute:02d}"


def badge_html(texte: str, couleur: str) -> str:
    # Badge colore generique (span HTML), reutilise par formatter_score et
    # partout ou une page a besoin d'une etiquette coloree inline.
    # Generic colored badge (HTML span), reused by formatter_score and
    # anywhere a page needs an inline colored label.
    return (
        f'<span style="background-color:{couleur}; color:white; padding:2px 10px; '
        f'border-radius:4px; font-weight:600;">{texte}</span>'
    )


def formatter_score(valeur: float) -> str:
    # Retourne une etiquette coloree (HTML) selon le score 0-100
    # Returns a colored (HTML) label based on a 0-100 score
    # < 40 : Risque Faible (vert) | 40-70 : Risque Modere (ambre) | > 70 : Risque Eleve (rouge)
    if valeur > 70:
        couleur, texte = "#E63946", "Risque Élevé"
    elif valeur >= 40:
        couleur, texte = "#F4A261", "Risque Modéré"
    else:
        couleur, texte = "#2A9D8F", "Risque Faible"
    return badge_html(texte, couleur)


def formatter_ref(run_id: str) -> str:
    # Affiche uniquement les 8 premiers caracteres du run_id
    # Displays only the first 8 characters of run_id
    return f"Réf. {run_id[:8]}"


def statut_pipeline(etat: dict) -> None:
    """
    Display the pipeline status in a professional, non-technical format.

    Args:
        etat: The pipeline_state.json dict (see pipelines/run_pipeline.py).

    Returns:
        None -- renders directly to the Streamlit page.
    """
    statut = etat.get("statut")
    details_gold = etat.get("etapes", {}).get("GOLD", {}).get("details", {})
    nb_clients = details_gold.get("customer_360_lignes", "N/A")
    date_affichee = formatter_date(etat["fin"]) if etat.get("fin") else "N/A"
    ligne_details = (
        f"Durée : {etat.get('duree_s', 'N/A')} s · "
        f"Clients traités : {nb_clients} · "
        f"{formatter_ref(etat.get('run_id', ''))}"
    )

    # SUCCES : encadre vert avec date, duree, nb clients, reference
    # SUCCESS: green box with date, duration, customer count, reference
    if statut == "SUCCESS":
        st.success(f"**Traitement réussi** -- {date_affichee}  \n{ligne_details}")
    # PARTIEL : donnees a jour mais le modele IA n'a pas pu etre reentraine --
    # encadre ambre, ni un succes complet ni un echec bloquant.
    # PARTIAL: data is current but the AI model could not be retrained --
    # amber box, neither a full success nor a blocking failure.
    elif statut == "PARTIAL":
        st.warning(
            f"**Données à jour, modèle IA non mis à jour** -- {date_affichee}  \n{ligne_details}"
        )
    # ECHEC : encadre rouge avec message clair, jamais de stacktrace
    # FAILURE: red box with a clear message, never a stacktrace
    else:
        erreurs = etat.get("erreurs", [])
        message = erreurs[-1]["message"] if erreurs else "Le traitement a rencontré un problème."
        st.error(f"**Traitement interrompu.** {message}")


# ------------------------------------------------------------------
# Composants
# ------------------------------------------------------------------
def kpi_card(colonne, label_cle, valeur, delta=None, aide=None):
    colonne.metric(label=t(label_cle), value=valeur, delta=delta, help=aide)


def alert_card(message, niveau="info"):
    fonction = {
        "info": st.info, "warning": st.warning, "error": st.error, "success": st.success,
    }.get(niveau, st.info)
    fonction(message)


def carte_kpi_coloree(titre: str, valeur, couleur: str, sous_texte: str = None) -> None:
    """
    Render a KPI card with a solid color accent (red/amber/blue/green),
    for indicators where the color itself carries business meaning
    (e.g. a churn-risk count should read as urgent, not neutral).

    Args:
        titre: Card label.
        valeur: Main value to display (already formatted).
        couleur: Hex accent color (see components.charts palette).
        sous_texte: Optional smaller line under the value (e.g. a delta).

    Returns:
        None -- renders directly to the Streamlit page.
    """
    # Carte HTML avec bordure et fond teinte -- st.metric ne permet pas de
    # colorer le fond, seulement la fleche de delta.
    # HTML card with a border and tinted background -- st.metric can't
    # color its background, only the delta arrow.
    sous_html = ""
    if sous_texte:
        sous_html = f'<div style="font-size:0.85rem; opacity:0.85; margin-top:4px;">{sous_texte}</div>'
    st.markdown(
        f"""
        <div style="background-color:{couleur}1A; border-left:4px solid {couleur};
                    border-radius:6px; padding:14px 18px; margin-bottom:8px;">
          <div style="font-size:0.85rem; color:{couleur}; font-weight:700;">{titre}</div>
          <div style="font-size:1.9rem; font-weight:700; color:#0b0b0b;">{valeur}</div>
          {sous_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def calculer_score_risque(df):
    """
    Compute a 0-100 composite business risk score per customer.

    The raw ML churn probability (ml_scores.score_churn) is too compressed
    on this small, low-churn portfolio (observed range ~1-14 out of 100) to
    usefully color-code or bucket customers. This blends it with the
    rule-based risk signals already used elsewhere in the platform into a
    score that actually spreads across the 0-100 range:
      - up to 40 points from recency (inactivity), capped at 90 days
      - up to 30 points if flagged delinquent (DPD >= 15j), else partial
        credit proportional to DPD up to 15 points
      - up to 20 points from open complaints, capped at 3
      - up to 10 points from the ML churn probability, min-max normalized
        across the portfolio

    Args:
        df: A DataFrame with recence_jours, flag_risque_delinquance,
            dpd_max, nb_reclamations_ouvertes and (optionally) score_churn.

    Returns:
        A pandas Series of scores in [0, 100], aligned with df's index.
    """
    dpd = df["dpd_max"].fillna(0) if "dpd_max" in df.columns else 0

    points_recence = (df["recence_jours"].clip(upper=90) / 90) * 40
    points_delinquance = df["flag_risque_delinquance"].astype(int) * 30 + (
        ~df["flag_risque_delinquance"] * (dpd / 15 * 15).clip(upper=15)
    )
    points_reclamations = (df["nb_reclamations_ouvertes"].clip(upper=3) / 3) * 20

    if "score_churn" in df.columns and df["score_churn"].notna().any():
        etendue = df["score_churn"].max() - df["score_churn"].min()
        ml_normalise = (df["score_churn"] - df["score_churn"].min()) / etendue if etendue else 0
        points_ml = ml_normalise.fillna(0) * 10
    else:
        points_ml = 0

    return (points_recence + points_delinquance + points_reclamations + points_ml).clip(upper=100)


def signature_footer():
    st.markdown("---")
    st.caption(t("common.footer"))


# ------------------------------------------------------------------
# Donnees (Gold + etat pipeline)
# ------------------------------------------------------------------
def donnees_disponibles():
    return DUCKDB_PATH.exists()


@st.cache_data(ttl=30)
def charger_table(nom_table, schema="main_marts"):
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        return con.execute(f"select * from {schema}.{nom_table}").df()
    finally:
        con.close()


def charger_customer_360():
    return charger_table("customer_360")


def charger_segments():
    return charger_table("segments")


def charger_nba():
    return charger_table("nba")


def charger_ml_scores():
    return charger_table("ml_scores", schema="main_ml")


def charger_customer_360_scored():
    """customer_360 enrichi du score de churn ML (si la table ml_scores existe)."""
    df = charger_customer_360()
    try:
        scores = charger_ml_scores()
        return df.merge(scores[["customer_id", "score_churn"]], on="customer_id", how="left")
    except Exception:
        df["score_churn"] = None
        return df


def charger_etat_pipeline():
    if not PIPELINE_STATE_FILE.exists():
        return None
    with open(PIPELINE_STATE_FILE, encoding="utf-8") as f:
        return json.load(f)
