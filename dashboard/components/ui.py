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
    # Toggle FR / EN sous forme de boutons radio horizontaux, plus rapide a
    # actionner qu'une liste deroulante pour un choix binaire.
    # FR / EN toggle as horizontal radio buttons, faster to operate than a
    # dropdown for a binary choice.
    init_langue()
    langue_actuelle = st.session_state["langue"]

    st.sidebar.markdown("---")
    st.sidebar.markdown(
        f"<p style='color:#A8B8D8;font-size:11px;"
        "text-transform:uppercase;letter-spacing:1px;"
        f"margin-bottom:8px'>{t('common.language_label')}</p>",
        unsafe_allow_html=True,
    )
    choix = st.sidebar.radio(
        label="",
        options=["🇫🇷 Français", "🇬🇧 English"],
        index=0 if langue_actuelle == "fr" else 1,
        horizontal=True,
        label_visibility="collapsed",
        key="_choix_langue",
    )
    nouvelle_langue = "fr" if "Français" in choix else "en"
    if nouvelle_langue != langue_actuelle:
        st.session_state["langue"] = nouvelle_langue
        st.rerun()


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
LABELS_FR = {
    # Identifiants et cles
    "customer_id": "Identifiant client",
    "account_id": "Identifiant compte",
    "txn_id": "Référence transaction",
    "run_id": "Identifiant d exécution",

    # Profil client
    "full_name": "Nom complet",
    "gender": "Sexe",
    "date_of_birth": "Date de naissance",
    "city": "Ville",
    "district": "Quartier",
    "occupation": "Profession",
    "segment": "Segment",
    "monthly_income_xof": "Revenu mensuel (FCFA)",
    "onboarding_date": "Date d entrée en relation",
    "preferred_channel": "Canal préféré",
    "kyc_level": "Niveau KYC",
    "risk_band": "Niveau de risque crédit",
    "marital_status": "Situation matrimoniale",

    # Booleens
    "mobile_app_active": "Application mobile activée",
    "internet_banking_active": "Banque en ligne activée",
    "mobile_money_linked": "Mobile money lié",
    "salary_domiciled": "Salaire domicilié",
    "marketing_opt_in": "Consentement marketing",

    # Comptes
    "account_type": "Type de compte",
    "avg_balance_90d_xof": "Solde moyen 90 jours (FCFA)",
    "current_balance_xof": "Solde actuel (FCFA)",
    "solde_total_xof": "Solde total (FCFA)",
    "solde_moyen_xof": "Solde moyen (FCFA)",
    "overdraft_limit_xof": "Plafond découvert (FCFA)",

    # Transactions
    "txn_type": "Type de transaction",
    "amount_xof": "Montant (FCFA)",
    "direction": "Sens",
    "channel_id": "Canal",
    "merchant_category": "Catégorie commerçant",
    "canal_majoritaire": "Canal principal",
    "nb_txn_30j": "Transactions (30 jours)",
    "nb_txn_90j": "Transactions (90 jours)",
    "nb_txn_180j": "Transactions (6 mois)",
    "volume_xof_90j": "Volume (90 jours, FCFA)",
    "recence_jours": "Jours depuis dernière transaction",
    "tendance_3m": "Tendance sur 3 mois",
    "nb_txn_internationales": "Transactions internationales",
    "montant_entrant_xof": "Montant entrant (FCFA)",
    "montant_sortant_xof": "Montant sortant (FCFA)",
    "nb_transactions": "Nombre de transactions",

    # Produits
    "nb_comptes": "Nombre de comptes",
    "nb_cartes": "Nombre de cartes",
    "nb_prets": "Nombre de prêts",
    "nb_produits_total": "Nombre de produits",
    "anciennete_jours": "Ancienneté (jours)",

    # Risque et churn
    "churn_flag": "Risque de départ",
    "churn_risk": "Risque de départ",
    "churn_score_ml": "Score de risque IA",
    "score_risque": "Score de risque",
    "score_risque_sql": "Score de risque (règles)",
    "flag_risque_delinquance": "Risque de délinquance",
    "delinquency_risk": "Risque de délinquance",
    "dpd_max": "Retard maximum (jours)",
    "nb_reclamations_12m": "Réclamations (12 mois)",
    "nb_reclamations_ouvertes": "Réclamations ouvertes",
    "nb_txn_disputees": "Transactions contestées",

    # Digital
    "score_digital": "Score d adoption digitale",
    "nb_canaux_digitaux": "Canaux digitaux actifs",
    "nb_canaux_digitaux_actifs": "Nombre de canaux digitaux actifs",
    "est_dormant_digital": "Inactif digital",

    # ML / IA
    "next_best_action": "Action recommandée",
    "score_confiance_nba": "Niveau de confiance",
    "auc_cv": "Performance (AUC)",
    "precision_cv": "Précision",
    "recall_cv": "Rappel",
    "f1_cv": "Score F1",

    # Offres
    "offer_type": "Type d offre",
    "accepted_flag": "Offre acceptée",
    "expected_value_xof": "Valeur potentielle (FCFA)",
    "taux_conversion": "Taux de conversion",

    # Interactions / reclamations
    "sentiment": "Sentiment",
    "resolved_flag": "Résolu",
    "resolution_time_hours": "Délai de résolution (heures)",
    "category": "Catégorie",
    "severity": "Sévérité",
    "compensation_xof": "Compensation (FCFA)",
    "nb_interactions": "Nombre d interactions",
    "nb_reclamations": "Nombre de réclamations",
    "nb_reclamations_severes": "Réclamations sévères",
    "a_severe": "Réclamation sévère",
    "taux_acceptation_offres_pct": "Taux d acceptation des offres (%)",
    "mois": "Mois",
    "bucket": "Niveau de risque",
    "taux_conversion_pct": "Taux de conversion (%)",
    "start_time": "Date d exécution",
    "metrics.auc": "Performance (AUC)",
    "metrics.accuracy": "Précision (accuracy)",
    "metrics.n_test": "Taille échantillon test",
    "metrics.n_positive_test": "Positifs (test)",
    "date_run": "Date",
    "auc": "Performance (AUC)",
    "feature": "Variable",
    "importance": "Importance",
    "colonne": "Variable",
    "psi": "Indice de dérive (PSI)",
    "drift": "Dérive détectée",

    # Valeurs categorielles
    "Low": "Faible",
    "Medium": "Modéré",
    "High": "Élevé",
    "True": "Oui",
    "False": "Non",
    "IN": "Crédit",
    "OUT": "Débit",
    "HAUSSE": "En hausse",
    "STABLE": "Stable",
    "BAISSE": "En baisse",
    "Open": "Ouverte",
    "Closed": "Clôturée",
    "Current": "Compte courant",
    "Savings": "Compte épargne",
    "Positive": "Positif",
    "Neutral": "Neutre",
    "Negative": "Négatif",

    # Statistiques tableau recapitulatif
    "nb_clients": "Nombre de clients",
    "revenu_moyen_xof": "Revenu moyen (FCFA)",
    "solde_moyen_xof_stat": "Solde moyen (FCFA)",
    "taux_churn_pct": "Taux de départ (%)",
    "taux_delinquance_pct": "Taux de délinquance (%)",
    "score_digital_moyen": "Score digital moyen",
    "reclamations_moyennes": "Réclamations moyennes",
    "offres_acceptees_moyennes": "Taux d acceptation offres",
    "taux_clients_avec_reclamation_pct": "Clients avec réclamation (%)",
}

LABELS_EN = {
    # Keys and identifiers
    "customer_id": "Customer ID",
    "account_id": "Account ID",
    "txn_id": "Transaction reference",
    "run_id": "Execution ID",

    # Customer profile
    "full_name": "Full name",
    "gender": "Gender",
    "date_of_birth": "Date of birth",
    "city": "City",
    "district": "District",
    "occupation": "Occupation",
    "segment": "Segment",
    "monthly_income_xof": "Monthly income (XOF)",
    "onboarding_date": "Onboarding date",
    "preferred_channel": "Preferred channel",
    "kyc_level": "KYC level",
    "risk_band": "Credit risk level",
    "marital_status": "Marital status",

    # Booleans
    "mobile_app_active": "Mobile app active",
    "internet_banking_active": "Internet banking active",
    "mobile_money_linked": "Mobile money linked",
    "salary_domiciled": "Salary domiciled",
    "marketing_opt_in": "Marketing opt-in",

    # Accounts
    "account_type": "Account type",
    "avg_balance_90d_xof": "Average balance 90 days (XOF)",
    "current_balance_xof": "Current balance (XOF)",
    "solde_total_xof": "Total balance (XOF)",
    "solde_moyen_xof": "Average balance (XOF)",
    "overdraft_limit_xof": "Overdraft limit (XOF)",

    # Transactions
    "txn_type": "Transaction type",
    "amount_xof": "Amount (XOF)",
    "direction": "Direction",
    "channel_id": "Channel",
    "merchant_category": "Merchant category",
    "canal_majoritaire": "Main channel",
    "nb_txn_30j": "Transactions (30 days)",
    "nb_txn_90j": "Transactions (90 days)",
    "nb_txn_180j": "Transactions (6 months)",
    "volume_xof_90j": "Volume (90 days, XOF)",
    "recence_jours": "Days since last transaction",
    "tendance_3m": "3-month trend",
    "nb_txn_internationales": "International transactions",
    "montant_entrant_xof": "Incoming amount (XOF)",
    "montant_sortant_xof": "Outgoing amount (XOF)",
    "nb_transactions": "Number of transactions",

    # Products
    "nb_comptes": "Number of accounts",
    "nb_cartes": "Number of cards",
    "nb_prets": "Number of loans",
    "nb_produits_total": "Number of products",
    "anciennete_jours": "Tenure (days)",

    # Risk and churn
    "churn_flag": "Churn risk",
    "churn_risk": "Churn risk",
    "churn_score_ml": "AI risk score",
    "score_risque": "Risk score",
    "score_risque_sql": "Risk score (rules)",
    "flag_risque_delinquance": "Delinquency risk",
    "delinquency_risk": "Delinquency risk",
    "dpd_max": "Maximum delay (days)",
    "nb_reclamations_12m": "Complaints (12 months)",
    "nb_reclamations_ouvertes": "Open complaints",
    "nb_txn_disputees": "Disputed transactions",

    # Digital
    "score_digital": "Digital adoption score",
    "nb_canaux_digitaux": "Active digital channels",
    "nb_canaux_digitaux_actifs": "Number of active digital channels",
    "est_dormant_digital": "Digitally inactive",

    # ML / AI
    "next_best_action": "Recommended action",
    "score_confiance_nba": "Confidence level",
    "auc_cv": "Performance (AUC)",
    "precision_cv": "Precision",
    "recall_cv": "Recall",
    "f1_cv": "F1 score",

    # Offers
    "offer_type": "Offer type",
    "accepted_flag": "Offer accepted",
    "expected_value_xof": "Potential value (XOF)",
    "taux_conversion": "Conversion rate",

    # Interactions / complaints
    "sentiment": "Sentiment",
    "resolved_flag": "Resolved",
    "resolution_time_hours": "Resolution time (hours)",
    "category": "Category",
    "severity": "Severity",
    "compensation_xof": "Compensation (XOF)",
    "nb_interactions": "Number of interactions",
    "nb_reclamations": "Number of complaints",
    "nb_reclamations_severes": "Severe complaints",
    "a_severe": "Severe complaint",
    "taux_acceptation_offres_pct": "Offer acceptance rate (%)",
    "mois": "Month",
    "bucket": "Risk level",
    "taux_conversion_pct": "Conversion rate (%)",
    "start_time": "Execution date",
    "metrics.auc": "Performance (AUC)",
    "metrics.accuracy": "Accuracy",
    "metrics.n_test": "Test sample size",
    "metrics.n_positive_test": "Positives (test)",
    "date_run": "Date",
    "auc": "Performance (AUC)",
    "feature": "Variable",
    "importance": "Importance",
    "colonne": "Variable",
    "psi": "Drift index (PSI)",
    "drift": "Drift detected",

    # Categorical values
    "Low": "Low",
    "Medium": "Medium",
    "High": "High",
    "True": "Yes",
    "False": "No",
    "IN": "Credit",
    "OUT": "Debit",
    "HAUSSE": "Rising",
    "STABLE": "Stable",
    "BAISSE": "Falling",
    "Open": "Open",
    "Closed": "Closed",
    "Current": "Checking account",
    "Savings": "Savings account",
    "Positive": "Positive",
    "Neutral": "Neutral",
    "Negative": "Negative",

    # Summary table statistics
    "nb_clients": "Number of customers",
    "revenu_moyen_xof": "Average income (XOF)",
    "solde_moyen_xof_stat": "Average balance (XOF)",
    "taux_churn_pct": "Churn rate (%)",
    "taux_delinquance_pct": "Delinquency rate (%)",
    "score_digital_moyen": "Average digital score",
    "reclamations_moyennes": "Average complaints",
    "offres_acceptees_moyennes": "Offer acceptance rate",
    "taux_clients_avec_reclamation_pct": "Customers with a complaint (%)",
}


def _labels() -> dict:
    # Dictionnaire de libelles de la langue courante (session_state['langue'])
    # Current language's label dictionary (session_state['langue'])
    return LABELS_EN if st.session_state.get("langue", "fr") == "en" else LABELS_FR


# Prefixes de colonnes one-hot (categorielles encodees par ml/data.py) --
# permet de traduire "segment_Mass" en "Segment : Mass" a la volee.
# One-hot column prefixes (categoricals encoded by ml/data.py) -- lets us
# translate "segment_Mass" into "Segment : Mass" on the fly.
_PREFIXES_CATEGORIELS_FR = {
    "segment": "Segment", "occupation": "Métier", "kyc_level": "Niveau KYC",
    "risk_band": "Niveau de risque", "marital_status": "Statut marital",
    "preferred_channel": "Canal préféré", "branch_type": "Type d agence", "gender": "Genre",
}
_PREFIXES_CATEGORIELS_EN = {
    "segment": "Segment", "occupation": "Occupation", "kyc_level": "KYC level",
    "risk_band": "Risk level", "marital_status": "Marital status",
    "preferred_channel": "Preferred channel", "branch_type": "Branch type", "gender": "Gender",
}


def _prefixes_categoriels() -> dict:
    langue = st.session_state.get("langue", "fr")
    return _PREFIXES_CATEGORIELS_EN if langue == "en" else _PREFIXES_CATEGORIELS_FR


_MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def libelle(cle):
    # Traduit une cle technique en libelle metier selon la langue courante
    # (retombe sur la cle si absente)
    # Translates a technical key into a business label for the current
    # language (falls back to the key if absent)
    return _labels().get(cle, cle)


def label(cle: str) -> str:
    # Retourne le libelle lisible d'une cle technique (colonne, statut...) --
    # a la difference de libelle(), retombe sur une version formatee
    # ("nb_txn_30j" -> "Nb txn 30j") plutot que sur la cle brute, car cette
    # fonction sert a habiller des en-tetes de colonnes/graphiques, jamais
    # a filtrer des valeurs de donnees.
    # Returns the readable label for a technical key (column, status...) --
    # unlike libelle(), falls back to a formatted version rather than the
    # raw key, since this function dresses up column/chart headers, never
    # data values used for filtering.
    return _labels().get(cle, cle.replace("_", " ").title())


def nettoyer_colonnes(df):
    # Renomme les colonnes d'un DataFrame selon le dictionnaire de libelles de
    # la langue courante, pour qu'aucun nom technique (underscore, snake_case)
    # n'apparaisse dans un tableau ou un graphique affiche a l'ecran.
    # Renames a DataFrame's columns according to the current language's label
    # dictionary, so no technical name (underscore, snake_case) ever appears
    # in a table or chart shown on screen.
    return df.rename(columns=_labels())


def libelle_feature(nom_technique):
    # Traduit un nom de feature ML (y compris les colonnes one-hot, ex:
    # "segment_Mass") en libelle metier lisible, selon la langue courante.
    # Translates an ML feature name (including one-hot columns, e.g.
    # "segment_Mass") into a readable business label, for the current language.
    labels_courant = _labels()
    if nom_technique in labels_courant:
        return labels_courant[nom_technique]
    for prefixe, libelle_prefixe in _prefixes_categoriels().items():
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


def titre_page(titre: str, sous_titre: str = "") -> None:
    # Affiche le titre de page centre et encadre, style bancaire
    # Displays the page title centered and framed, banking style
    st.markdown(
        f"""
        <div style="
            background: linear-gradient(135deg, #1A1A2E 0%, #2C3E7A 100%);
            border-radius: 10px;
            padding: 24px 32px;
            margin-bottom: 24px;
            text-align: center;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        ">
            <h1 style="
                color: #FFFFFF;
                font-size: 28px;
                font-weight: 700;
                margin: 0;
                letter-spacing: 1px;
            ">{titre}</h1>
            <p style="
                color: #A8B8D8;
                font-size: 13px;
                margin: 8px 0 0 0;
                font-style: italic;
            ">{sous_titre}</p>
            <div style="
                width: 60px;
                height: 3px;
                background: #E63946;
                margin: 12px auto 0 auto;
                border-radius: 2px;
            "></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def injecter_css_global() -> None:
    # Charte visuelle unique (couleurs, cartes KPI, tableaux, boutons,
    # inputs, encadres info/warning/error), appelee sur chaque page pour
    # garantir une apparence identique -- Streamlit ne partage pas le CSS
    # entre les scripts du dossier pages/.
    # Single visual identity (colors, KPI cards, tables, buttons, inputs,
    # info/warning/error boxes), called on every page to guarantee an
    # identical look -- Streamlit does not share CSS across pages/ scripts.
    st.markdown(
        """
        <style>
          .block-container { padding-top: 2rem; }
          [data-testid="stMetricValue"] { font-size: 1.6rem; }
          footer { visibility: hidden; }

          /* Fond page */
          .stApp { background-color: #FAFBFC; }

          /* Sidebar fond sombre */
          [data-testid="stSidebar"] {
              background-color: #1A1A2E !important;
          }
          [data-testid="stSidebar"] * {
              color: #FFFFFF !important;
          }
          [data-testid="stSidebar"] a:hover {
              color: #E63946 !important;
          }

          /* KPI cards */
          [data-testid="stMetric"] {
              background: #FFFFFF;
              border: 1px solid #E8ECF0;
              border-radius: 10px;
              padding: 16px;
              box-shadow: 0 2px 8px rgba(0,0,0,0.06);
          }

          /* Tableaux */
          [data-testid="stDataFrame"] {
              border-radius: 8px;
              overflow: hidden;
              border: 1px solid #E8ECF0;
          }

          /* Boutons */
          .stButton button {
              background-color: #1A1A2E;
              color: white;
              border-radius: 6px;
              font-weight: 600;
              border: none;
              padding: 8px 20px;
              transition: background-color 0.2s;
          }
          .stButton button:hover {
              background-color: #E63946;
          }

          /* Inputs */
          .stTextInput input, .stSelectbox select {
              border-radius: 6px;
              border: 1px solid #D0D7DE;
              padding: 8px 12px;
          }

          /* Info boxes */
          .stInfo {
              background-color: #EBF5FB;
              border-left: 4px solid #457B9D;
              border-radius: 0 8px 8px 0;
          }

          /* Warning boxes */
          .stWarning {
              background-color: #FEF9E7;
              border-left: 4px solid #F4A261;
          }

          /* Error boxes */
          .stError {
              background-color: #FDEDEC;
              border-left: 4px solid #E63946;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def logo_sidebar() -> None:
    # Logo dataBank CI affiche en haut de la sidebar, au-dessus de la
    # navigation automatique des pages Streamlit.
    # dataBank CI logo shown at the top of the sidebar, above Streamlit's
    # automatic page navigation.
    st.sidebar.markdown(
        """
        <div style="
            text-align: center;
            padding: 20px 10px 10px 10px;
            border-bottom: 2px solid #E63946;
            margin-bottom: 10px;
        ">
            <div style="font-size: 28px;">🏦</div>
            <div style="
                font-size: 16px;
                font-weight: 700;
                color: #FFFFFF;
                letter-spacing: 1px;
                margin-top: 6px;
            ">dataBank CI</div>
            <div style="
                font-size: 10px;
                color: #A8B8D8;
                margin-top: 2px;
                letter-spacing: 2px;
                text-transform: uppercase;
            ">Customer 360</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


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
