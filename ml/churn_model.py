"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Modele de churn : XGBoost + validation croisee stratifiee 5-fold (dataset
petit = 140 observations), tracking complet dans MLflow.
"""

import mlflow
import mlflow.xgboost
import numpy as np
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import roc_auc_score
from xgboost import XGBClassifier

from config import AUC_MIN_CHURN, MLFLOW_EXPERIMENT, MLFLOW_TRACKING_URI
from ml.features import construire_features
from src.logger import log_event, setup_logger, tracer

logger = setup_logger("churn_model", "ml")

# max_depth faible + regularisation : dataset petit (140 obs, 5 positifs),
# on privilegie la generalisation a la complexite du modele.
# Low max_depth + regularization: small dataset (140 obs, 5 positives),
# we favor generalization over model complexity.
PARAMS_XGB = dict(
    n_estimators=150,
    max_depth=2,
    learning_rate=0.05,
    subsample=0.8,
    colsample_bytree=0.7,
    reg_lambda=2.0,
    min_child_weight=2,
    eval_metric="auc",
    random_state=42,
    n_jobs=1,  # determinisme complet (le calcul multi-thread de 'hist' n'est pas reproductible bit-a-bit)
)


@tracer("ML", "TRAIN_CHURN", logger)
def entrainer_churn(X=None, y=None, n_splits=5):
    # Entraine un XGBoost avec CV stratifiee 5-fold
    # Trains an XGBoost model with stratified 5-fold CV
    # Logue tout dans MLflow (params, AUC par fold, AUC moyenne, modele
    # final, feature importance) et retourne (modele_final, auc_moyenne, run_id).
    # Logs everything to MLflow (params, per-fold AUC, mean AUC, final
    # model, feature importance) and returns (modele_final, auc_moyenne, run_id).
    if X is None or y is None:
        X, y, _ = construire_features()

    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    mlflow.set_experiment(MLFLOW_EXPERIMENT)

    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
    aucs = []

    with mlflow.start_run() as run:
        mlflow.log_params(PARAMS_XGB)
        mlflow.log_param("n_splits", n_splits)
        mlflow.log_param("n_observations", len(X))
        mlflow.log_param("n_features", X.shape[1])
        mlflow.log_param("taux_churn", float(y.mean()))

        # Une passe par fold : entraine sur 4/5, evalue l'AUC sur le 5e
        # One pass per fold: trains on 4/5, evaluates AUC on the 5th
        for fold, (idx_train, idx_test) in enumerate(skf.split(X, y)):
            modele_fold = XGBClassifier(**PARAMS_XGB)
            modele_fold.fit(X.iloc[idx_train], y.iloc[idx_train])
            proba = modele_fold.predict_proba(X.iloc[idx_test])[:, 1]
            auc_fold = roc_auc_score(y.iloc[idx_test], proba)
            aucs.append(auc_fold)
            mlflow.log_metric("auc_fold", auc_fold, step=fold)
            log_event(
                logger, "DEBUG", "ML", "TRAIN_CHURN", f"fold {fold}",
                {"auc": round(auc_fold, 4)},
            )

        auc_moyenne = float(np.mean(aucs))
        auc_std = float(np.std(aucs))
        mlflow.log_metric("auc_cv_mean", auc_moyenne)
        mlflow.log_metric("auc_cv_std", auc_std)

        # Modele final entraine sur 100% des donnees, utilise pour le scoring
        # Final model trained on 100% of the data, used for scoring
        modele_final = XGBClassifier(**PARAMS_XGB)
        modele_final.fit(X, y)
        mlflow.xgboost.log_model(modele_final, artifact_path="model")

        importances = dict(zip(X.columns, modele_final.feature_importances_.tolist()))
        top10 = dict(sorted(importances.items(), key=lambda kv: kv[1], reverse=True)[:10])
        mlflow.log_dict(top10, "feature_importance_top10.json")

        log_event(
            logger, "INFO", "ML", "TRAIN_CHURN", "entrainement termine",
            {
                "auc_cv_mean": round(auc_moyenne, 4),
                "auc_cv_std": round(auc_std, 4),
                "run_id": run.info.run_id,
                "seuil_min": AUC_MIN_CHURN,
            },
        )

        return modele_final, auc_moyenne, run.info.run_id


if __name__ == "__main__":
    modele, auc, run_id = entrainer_churn()
    print(f"AUC CV moyenne : {auc:.4f} (seuil minimum {AUC_MIN_CHURN}) | run_id={run_id}")
