"""
Compare plusieurs modeles de churn sur 2 scenarios de donnees (Etape 4/5).
Compares several churn models across 2 data scenarios.

Analytics Engineer : Ibrahima TRAORE

# CONCEPT : Etude comparative (Model Selection)
# On ne choisit pas un modele par preference personnelle. On teste
# plusieurs modeles sur les MEMES donnees avec les MEMES metriques et on
# selectionne objectivement. C'est la demarche scientifique appliquee au ML.
#
# DEUX SCENARIOS OBLIGATOIRES :
# Scenario A : n=140 reels (ce qu'on a VRAIMENT, sans injection de signal)
# Scenario B : n=540 enrichis (reels + synthetiques, signal partiellement injecte)
# Comparer les deux montre l'impact de l'enrichissement -- et rappelle
# une limite deja documentee a l'Etape 0d : les features synthetiques
# sont generees CONDITIONNELLEMENT au label churn (pour que le modele ait
# quelque chose a apprendre), donc un AUC eleve en Scenario B mesure en
# partie la capacite du modele a retrouver une regle INJECTEE, pas un
# signal decouvert dans des donnees de terrain. Scenario A, lui, mesure
# le signal REEL (mais sur seulement 140 observations et 22 positifs --
# une estimation a haute variance). Les deux sont utiles, pour des
# raisons differentes : ne jamais presenter le AUC du Scenario B comme
# une preuve de performance en production.
"""

import warnings

import duckdb
import mlflow
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import GaussianNB
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from config import DUCKDB_PATH, MLRUNS_DIR
from ml.data import COLONNES_CATEGORIELLES, get_X_y, load_data, split_data
from src.logger import log_event, setup_logger

logger = setup_logger("model_comparison", "ml")

MLFLOW_EXPERIMENT_COMPARISON = "databank-churn-model-comparison"
N_SPLITS_CV = 5
SEED = 42


def _encoder_pour_comparaison(X: pd.DataFrame) -> pd.DataFrame:
    """
    Encode X pour l'etude comparative -- one-hot sur l'ensemble du jeu,
    AVANT la validation croisee.

    # SIMPLIFICATION ASSUMEE : le pipeline de PRODUCTION (ml/data.py,
    # preprocess_data) fit STRICTEMENT sur le train et transforme le test
    # separement, pour eviter toute fuite (voir Etape 3 du brief, piege
    # scaler.fit_transform(X_test)). Ici, pour une etude COMPARATIVE dont
    # le but est de CLASSER plusieurs algorithmes entre eux (pas de
    # mesurer une performance de production a deployer), encoder une fois
    # sur l'ensemble du jeu avant le K-Fold est une pratique courante et
    # documentee -- la fuite potentielle (les categories du fold de test
    # influencent l'encodage) est mineure ici car les categories
    # (segment, gender...) sont peu nombreuses et presentes dans presque
    # tous les folds. Ne PAS reproduire cette simplification dans un
    # pipeline de scoring reel -- utiliser ml.data.preprocess_data.
    """
    X = X.copy()
    for colonne in X.select_dtypes(include="bool").columns:
        X[colonne] = X[colonne].astype(int)
    categorielles_presentes = [c for c in COLONNES_CATEGORIELLES if c in X.columns]
    X = pd.get_dummies(X, columns=categorielles_presentes, drop_first=True, dtype=int)
    return X.fillna(0)


def _cross_valider(nom_modele: str, modele_factory, X: pd.DataFrame, y: pd.Series) -> dict:
    """
    Validation croisee stratifiee a 5 folds -- retourne moyenne/ecart-type
    de AUC, Recall, Precision, F1.

    # POURQUOI StratifiedKFold ET NON KFold SIMPLE :
    # Avec 22 positifs sur 140 (Scenario A) ou 65 sur 540 (Scenario B), un
    # decoupage non stratifie pourrait produire un fold de test avec 0 ou
    # 1 seul positif -- rendant Recall/Precision instables ou indefinis.
    # StratifiedKFold garantit que chaque fold conserve environ le meme
    # taux de churn que le dataset complet.
    #
    # POURQUOI RECALL EST LA METRIQUE PRIORITAIRE EN BANQUE :
    # Un faux negatif (churner non detecte) = un client perdu sans
    # tentative de retention. Un faux positif (non-churner traite comme
    # churner) = un appel de conseiller "pour rien", cout marginal faible.
    # Le cout d'un faux negatif est structurellement plus eleve que celui
    # d'un faux positif -- Recall prime sur Precision en premiere lecture.
    """
    cv = StratifiedKFold(n_splits=N_SPLITS_CV, shuffle=True, random_state=SEED)
    metriques = {"auc": [], "recall": [], "precision": [], "f1": []}

    for train_idx, test_idx in cv.split(X, y):
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

        modele = modele_factory(y_train)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # GaussianNB/LogReg emettent des warnings benins sur petits folds
            modele.fit(X_train, y_train)

        proba = modele.predict_proba(X_test)[:, 1]
        pred = (proba >= 0.5).astype(int)

        metriques["auc"].append(roc_auc_score(y_test, proba))
        metriques["recall"].append(recall_score(y_test, pred, zero_division=0))
        metriques["precision"].append(precision_score(y_test, pred, zero_division=0))
        metriques["f1"].append(f1_score(y_test, pred, zero_division=0))

    resultat = {f"{m}_mean": float(np.mean(v)) for m, v in metriques.items()}
    resultat.update({f"{m}_std": float(np.std(v)) for m, v in metriques.items()})
    resultat["nom_modele"] = nom_modele
    return resultat


def _feature_importance_top5(nom_modele: str, modele, colonnes: list) -> list:
    # GaussianNB n'expose pas d'importance de feature (hypothese de
    # normalite par variable, pas de coefficient lineaire) -- documente,
    # pas un bug.
    if hasattr(modele, "feature_importances_"):
        valeurs = modele.feature_importances_
    elif hasattr(modele, "coef_"):
        valeurs = np.abs(modele.coef_[0])
    else:
        return []
    top5 = sorted(zip(colonnes, valeurs), key=lambda t: t[1], reverse=True)[:5]
    return [f"{nom}={round(float(val), 4)}" for nom, val in top5]


# =====================================================================
# SCENARIO A -- n=140 reels uniquement
# =====================================================================
def modeles_scenario_a() -> dict:
    """
    # LogisticRegression(class_weight='balanced') :
    #   POURQUOI ADAPTE : peu de parametres, stable sur n=140.
    #   INTERPRETATION : un coefficient positif sur recence_jours signifie
    #   que chaque jour d'inactivite supplementaire augmente le risque de
    #   depart -- lisible et explicable a un comite de credit.
    #   REGLEMENTAIRE : accepte Bale II/III pour le scoring de risque.
    #
    # DecisionTreeClassifier(max_depth=4) :
    #   POURQUOI ADAPTE : visuel, interpretable, pas d'overfitting avec
    #   max_depth=4 (regle empirique : profondeur <= log2(n) ~= log2(140) = 7,
    #   on reste volontairement en dessous).
    #   LIMITE : instable -- un seul arbre = variance elevee, un tirage
    #   different du train peut produire un arbre tres different.
    #
    # GaussianNB() :
    #   POURQUOI ADAPTE : excellent sur tres petits datasets (peu de
    #   parametres a estimer : juste moyenne/variance par feature/classe).
    #   HYPOTHESE : chaque feature suit une loi normale conditionnellement
    #   a la classe -- souvent fausse en pratique (ex : nb_reclamations
    #   est une variable de comptage, pas gaussienne), mais reste un bon
    #   baseline rapide.
    """
    return {
        "LogisticRegression": lambda y_train: LogisticRegression(
            class_weight="balanced", max_iter=1000, random_state=SEED
        ),
        "DecisionTree": lambda y_train: DecisionTreeClassifier(
            max_depth=4, class_weight="balanced", random_state=SEED
        ),
        "GaussianNB": lambda y_train: GaussianNB(),
    }


# =====================================================================
# SCENARIO B -- n=540 (reels + synthetiques)
# =====================================================================
def modeles_scenario_b() -> dict:
    """
    # LogisticRegression(class_weight='balanced') :
    #   Reference reglementaire dans tous les cas -- sert de point de
    #   comparaison stable entre Scenario A et B.
    #
    # RandomForestClassifier(n_estimators=200) :
    #   POURQUOI ADAPTE sur n=540 : ensemble de 200 arbres, la force du
    #   nombre compense l'instabilite d'un seul arbre. class_weight=
    #   'balanced' compense automatiquement le desequilibre 88%/12%.
    #   INTERPRETATION : feature_importances_ montre les variables cles.
    #   AVANTAGE vs XGBoost : moins d'hyperparametres a tuner, plus robuste
    #   par defaut.
    #
    # XGBClassifier(scale_pos_weight=...) :
    #   POURQUOI scale_pos_weight : calcule dynamiquement =
    #   (n_negatifs / n_positifs) sur le TRAIN de chaque fold -- pas une
    #   constante fixe, pour rester correct meme si la composition du
    #   train varie legerement d'un fold a l'autre.
    #   POURQUOI max_depth=4 : evite l'overfitting sur n=540 (encore petit
    #   pour du boosting sans cette contrainte).
    """
    def _xgb_factory(y_train):
        n_pos = int(y_train.sum())
        n_neg = int(len(y_train) - n_pos)
        return XGBClassifier(
            scale_pos_weight=(n_neg / n_pos) if n_pos > 0 else 1.0,
            eval_metric="auc",
            n_estimators=100,
            max_depth=4,
            random_state=SEED,
            n_jobs=1,
        )

    return {
        "LogisticRegression": lambda y_train: LogisticRegression(
            class_weight="balanced", max_iter=1000, random_state=SEED
        ),
        "RandomForest": lambda y_train: RandomForestClassifier(
            n_estimators=200, class_weight="balanced", random_state=SEED
        ),
        "XGBoost": _xgb_factory,
    }


def executer_comparaison() -> pd.DataFrame:
    """Execute les 2 scenarios, logue chaque run dans MLflow, retourne le tableau comparatif."""
    mlflow.set_tracking_uri(str(MLRUNS_DIR))
    mlflow.set_experiment(MLFLOW_EXPERIMENT_COMPARISON)

    resultats = []

    for nom_scenario, use_synthetic, modeles in [
        ("A_reel_140", False, modeles_scenario_a()),
        ("B_enrichi_540", True, modeles_scenario_b()),
    ]:
        df = load_data(str(DUCKDB_PATH), use_synthetic=use_synthetic)
        X, y = get_X_y(df)
        X_encode = _encoder_pour_comparaison(X)

        for nom_modele, factory in modeles.items():
            resultat_cv = _cross_valider(f"{nom_scenario}/{nom_modele}", factory, X_encode, y)

            # Modele final entraine sur tout le scenario, pour extraire l'importance des features
            modele_final = factory(y)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                modele_final.fit(X_encode, y)
            top5 = _feature_importance_top5(nom_modele, modele_final, list(X_encode.columns))

            with mlflow.start_run(run_name=f"{nom_scenario}_{nom_modele}"):
                mlflow.log_param("scenario", nom_scenario)
                mlflow.log_param("model_type", nom_modele)
                mlflow.log_param("n_observations", len(y))
                mlflow.log_param("n_positifs", int(y.sum()))
                for cle, valeur in resultat_cv.items():
                    if cle != "nom_modele":
                        mlflow.log_metric(cle, valeur)

            resultats.append(
                {
                    "scenario": nom_scenario, "modele": nom_modele, "n": len(y), "n_positifs": int(y.sum()),
                    **{k: v for k, v in resultat_cv.items() if k != "nom_modele"},
                    "top5_features": " | ".join(top5),
                }
            )
            log_event(
                logger, "INFO", "ML", "MODEL_COMPARISON",
                f"{nom_scenario}/{nom_modele} evalue",
                {"auc_mean": round(resultat_cv["auc_mean"], 3),
                 "recall_mean": round(resultat_cv["recall_mean"], 3)},
            )

    return pd.DataFrame(resultats)


def _narratif_impact_business(df_reel_test_predictions: pd.DataFrame) -> str:
    """
    Traduit les metriques en langage banquier avec des CHIFFRES REELS
    (jamais des exemples inventes) -- calcules sur un split 80/20 du
    Scenario A (Regression Logistique, seed=42, meme split que
    ml.data.split_data).
    """
    n_hvar = int(df_reel_test_predictions["is_high_value_at_risk"].sum())
    n_hvar_detectes = int(
        df_reel_test_predictions.loc[
            df_reel_test_predictions["is_high_value_at_risk"], "predit_churn"
        ].sum()
    )
    nbi_moyen_premier = df_reel_test_predictions.loc[
        df_reel_test_predictions["segment"] == "Premier", "nbi_estime_xof"
    ].mean()
    solde_sauve = n_hvar_detectes * (nbi_moyen_premier if not np.isnan(nbi_moyen_premier) else 0)

    if n_hvar == 0:
        return (
            "Aucun client HIGH_VALUE_AT_RISK dans ce split de test particulier "
            "(echantillon de 28 clients reels) -- reexecuter sur l'ensemble du "
            "portefeuille (dashboard, page Retention) pour une vue complete."
        )
    return (
        f"Sur {n_hvar} client(s) classe(s) HIGH_VALUE_AT_RISK dans ce jeu de test, "
        f"le modele en detecte {n_hvar_detectes} correctement (Recall sous-groupe = "
        f"{n_hvar_detectes / n_hvar:.0%}). Le NBI moyen d'un client Premier etant "
        f"d'environ {nbi_moyen_premier:,.0f} XOF/an, detecter {n_hvar_detectes}/{n_hvar} "
        f"clients a risque represente un NBI potentiellement preservable d'environ "
        f"{solde_sauve:,.0f} XOF/an, sous reserve qu'une action de retention reussisse."
    )


def generer_docs_model_comparison(df_resultats: pd.DataFrame, chemin_sortie: str) -> None:
    """Genere docs/model_comparison.md avec table comparative + langage banquier."""
    # Narratif business : split 80/20 reproductible sur le Scenario A (140 reels)
    df_reel = load_data(str(DUCKDB_PATH), use_synthetic=False)
    X, y = get_X_y(df_reel)
    X_encode = _encoder_pour_comparaison(X)
    X_train, X_test, y_train, y_test = split_data(X_encode, y, random_state=SEED)

    modele_narratif = LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEED)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        modele_narratif.fit(X_train, y_train)
    predictions = (modele_narratif.predict_proba(X_test)[:, 1] >= 0.5).astype(int)

    # is_high_value_at_risk vit dans customer_360 (colonne ontologique), pas
    # dans ml_features (vue volontairement limitee aux features d'entrainement,
    # voir dbt_project/models/marts/ml_features.sql) -- on la recupere a part.
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    df_ontologie = con.execute(
        "select customer_id, is_high_value_at_risk from main_marts.customer_360 where not is_synthetic"
    ).df()
    con.close()

    df_test_contexte = df_reel.loc[X_test.index, ["customer_id", "segment", "nbi_estime_xof"]].copy()
    df_test_contexte = df_test_contexte.merge(df_ontologie, on="customer_id", how="left")
    df_test_contexte["predit_churn"] = predictions

    narratif = _narratif_impact_business(df_test_contexte)

    lignes = [
        "# Étude comparative des modèles de churn",
        "",
        "Auteur : Ibrahima TRAORÉ — Analytics Engineer",
        "",
        "## Pourquoi une étude comparative plutôt qu'un choix unique",
        "",
        "On ne choisit pas un modèle par préférence personnelle : on teste plusieurs",
        "algorithmes sur les mêmes données avec les mêmes métriques, en validation",
        "croisée stratifiée à 5 folds (`StratifiedKFold`, seed=42 pour la reproductibilité),",
        "et on sélectionne objectivement. Deux scénarios sont comparés :",
        "",
        "- **Scénario A** : 140 clients réels uniquement — mesure le signal RÉEL,",
        "  mais sur un échantillon petit (22 positifs) à haute variance.",
        "- **Scénario B** : 540 clients (140 réels + 400 synthétiques) — le volume",
        "  permet des modèles plus riches (Random Forest, XGBoost), mais une partie",
        "  du signal appris est INJECTÉE par construction (voir",
        "  `docs/synthetic_data_rationale.md`) : un AUC élevé en Scénario B ne",
        "  prouve pas une performance de production, il prouve que le modèle",
        "  retrouve la règle qui a servi à générer les données synthétiques.",
        "",
        "## Résultats (validation croisée 5 folds)",
        "",
        "| Scénario | Modèle | AUC (moy ± std) | Recall (moy) | Precision (moy) | F1 (moy) |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in df_resultats.iterrows():
        lignes.append(
            f"| {r['scenario']} | {r['modele']} | {r['auc_mean']:.3f} ± {r['auc_std']:.3f} "
            f"| {r['recall_mean']:.2f} | {r['precision_mean']:.2f} | {r['f1_mean']:.2f} |"
        )

    lignes += [
        "",
        "## Pourquoi le Recall prime sur la Precision en contexte bancaire",
        "",
        "Un faux négatif (churner non détecté) coûte un client perdu sans tentative",
        "de rétention. Un faux positif (non-churner classé à risque) coûte un appel",
        "de conseiller « pour rien ». Le premier coût est structurellement plus élevé",
        "que le second — on optimise le Recall en priorité, sans négliger la Precision",
        "(un taux de faux positifs trop élevé use la crédibilité du modèle auprès des",
        "conseillers commerciaux).",
        "",
        "## Traduction en impact business (chiffres mesurés, pas d'exemple générique)",
        "",
        narratif,
        "",
        "## Feature importance (top 5 par modèle)",
        "",
        "| Scénario | Modèle | Top 5 features |",
        "|---|---|---|",
    ]
    for _, r in df_resultats.iterrows():
        lignes.append(f"| {r['scenario']} | {r['modele']} | {r['top5_features']} |")

    lignes += [
        "",
        "## Limites assumées",
        "",
        "- L'encodage one-hot de cette étude est calculé une fois sur l'ensemble du",
        "  jeu avant validation croisée (simplification pour une étude comparative,",
        "  documentée dans `ml/model_comparison.py::_encoder_pour_comparaison`) —",
        "  différent du pipeline de production (`ml/data.py`) qui fit strictement",
        "  sur le train pour éviter toute fuite.",
        "- GaussianNB n'expose pas d'importance de feature (pas de coefficient",
        "  linéaire ni d'arbre) — cellule laissée vide intentionnellement.",
        "- Le narratif business ci-dessus est calculé sur UN split 80/20 (28 clients",
        "  de test), pas sur l'ensemble du portefeuille — les volumes absolus sont",
        "  indicatifs, pas des totaux de portefeuille.",
    ]

    with open(chemin_sortie, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")

    log_event(
        logger, "INFO", "ML", "MODEL_COMPARISON",
        "docs/model_comparison.md genere", {"chemin": chemin_sortie},
    )


if __name__ == "__main__":
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)

    df_resultats = executer_comparaison()
    print(df_resultats.drop(columns=["top5_features"]).to_string(index=False))

    from config import BASE_DIR
    chemin_docs = str(BASE_DIR / "docs" / "model_comparison.md")
    generer_docs_model_comparison(df_resultats, chemin_docs)
    print(f"\nRapport ecrit : {chemin_docs}")
