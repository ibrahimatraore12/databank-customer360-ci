# Decisions MLOps — dataBank CI Customer 360

**Analytics Engineer : Ibrahima TRAORE**

## 1. Pourquoi XGBoost

- Dataset tabulaire, petit (140 observations), fortement desequilibre
  (5 clients en churn, 3.6 %) -- un boosting d'arbres regularise generalise
  mieux qu'un reseau de neurones sur un volume aussi faible, et reste
  interpretable (feature importance native).
- Hyperparametres volontairement conservateurs pour limiter le sur-apprentissage
  vu le volume : `max_depth=2`, `n_estimators=150`, `learning_rate=0.05`,
  `subsample=0.8`, `colsample_bytree=0.7`, `reg_lambda=2.0`, `min_child_weight=2`
  (voir `ml/churn_model.py::PARAMS_XGB`).
- Alternative ecartee : regression logistique (`ml/propension_model.py`,
  utilisee pour la propension au cross-sell plutot que pour le churn) --
  moins adaptee aux interactions non lineaires entre variables
  comportementales (recence, engagement, credit).

## 2. Feature store et fuite de donnees (data leakage)

`churn_flag` est **defini** comme `recence_jours > 60` (voir
`dbt_project/models/marts/customer_360.sql`). Entrainer un modele avec
`recence_jours` (ou `derniere_txn_datetime`) en feature serait tautologique :
le modele apprendrait uniquement le seuil de definition du label, pas un
comportement predictif exploitable en amont.

`ml/features.py::COLONNES_EXCLUES` retire explicitement ces colonnes (ainsi
que les identifiants et dates brutes), pour ne garder que des signaux
predictifs legitimes : profil, position financiere, activite hors recence
(volumes, montants), engagement, credit.

## 3. Validation croisee et volume de donnees

CV stratifiee 5-fold (`StratifiedKFold`) -- avec seulement 5 positifs sur 140,
chaque fold de test ne contient qu'1 seul client en churn en moyenne : l'AUC
par fold est donc tres volatile (observe entre 0.37 et 1.0 selon le fold), mais
l'**AUC moyenne sur 5 folds reste un estimateur raisonnable** de la capacite de
generalisation. AUC CV obtenue : **0.76** (>= seuil `AUC_MIN_CHURN = 0.70`).

**Limite connue et assumee** : avec un volume aussi faible, `auc_cv_std` (loggee
dans MLflow a chaque run) est elevee (~0.23). Ne pas sur-interpreter un AUC
individuel comme une garantie de performance en production -- le suivi de
`auc_cv_mean` dans le temps (page ML Insights) est plus informatif que la
valeur d'un seul run.

## 4. Determinisme

`n_jobs=1` est fixe explicitement dans `PARAMS_XGB`. Sans cela, le tree method
`hist` de XGBoost n'est pas reproductible bit-a-bit entre executions
multi-threadees (ordre de sommation flottante non garanti) : deux runs avec le
meme `random_state=42` produisaient des AUC differentes (0.80 puis 0.76 sur
des executions successives, observe pendant le developpement). Avec
`n_jobs=1`, le meme run reproduit exactement le meme resultat -- essentiel
pour comparer honnetement un challenger a son champion.

## 5. Politique de versioning (MLflow Model Registry)

A chaque run de `pipelines/run_ml_pipeline.py` :

1. Charge le champion actuel (stage `Production`).
2. Detecte le drift PSI entre les features du run courant et le snapshot
   precedent (`data/ml_features_snapshot.parquet`, non versionne). Sans
   snapshot anterieur (premier run), le drift est ignore et logue en INFO.
3. Entraine un nouveau challenger (CV 5-fold + modele final sur 100 % des
   donnees).
4. Enregistre le challenger dans le Registry, compare son AUC au champion.
5. **Promotion** si `AUC_nouveau > AUC_champion` ET `AUC_nouveau >= 0.70` --
   l'ancien champion passe en stage `Archived` (jamais supprime).
6. Sinon, le champion est conserve ; le challenger est archive et la decision
   est loguee (`logs/ml_*.log`, niveau WARNING) et reportee dans
   `pipeline_state.json["avertissements"]`.
7. Le champion actif (nouveau ou conserve) est applique aux 140 clients.
8. Les scores sont ecrits dans `main_ml.ml_scores` (DuckDB).

## 6. Rollback

```bash
# 1. Repositionner manuellement une version anterieure en Production
mlflow models transition --model-name databank-churn-model \
    --version <N> --stage Production

# 2. Reappliquer ce champion aux clients sans reentrainer
python -m pipelines.run_ml_pipeline --skip-training
```

`--skip-training` (voir `pipelines/run_ml_pipeline.py`) saute entierement les
etapes 1 a 6 : il recharge le champion actuellement en `Production` (celui
repositionne manuellement a l'etape 1) et ne fait que reappliquer le scoring
(etapes 7-8). Aucun entrainement, aucune ecriture dans le Registry.

## 7. Suivi

Page dashboard `06_ml_insights.py` : version champion + AUC, historique complet
des runs (`mlflow.search_runs`), feature importance top 10 (artefact MLflow
`feature_importance_top10.json`), rapport de drift PSI (artefact
`drift_report.json`), bouton "Forcer le reentrainement".
