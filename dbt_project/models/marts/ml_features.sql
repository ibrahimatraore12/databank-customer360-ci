-- Mart Gold dediee au ML (Etape 4) : sous-ensemble de customer_360 limite
-- aux colonnes pertinentes pour le scoring de churn -- pas toutes les
-- colonnes de customer_360 (ex : full_name, last_contact_date, branch_name
-- n'ont aucune valeur predictive et n'ont rien a faire dans une matrice
-- de features). Vue (pas table) : recalculee a chaque requete, jamais
-- desynchronisee de customer_360.
select
    customer_id,
    is_synthetic,
    churn_flag,

    -- Comportement transactionnel
    recence_jours,
    nb_txn_90j,
    nb_transactions,
    tendance_3m,

    -- Engagement digital et produits
    score_digital,
    nb_canaux_digitaux_actifs,
    nb_produits_total,
    nb_comptes,
    nb_cartes,
    nb_prets,

    -- Satisfaction
    nb_reclamations,
    nb_reclamations_ouvertes,

    -- Fidelite structurelle
    salaire_domicilie,
    anciennete_jours,

    -- Capacite financiere
    monthly_income_xof,
    solde_moyen_90j_xof,

    -- Risque credit
    risk_band,
    dpd_max,
    flag_risque_delinquance,

    -- Profil (categorielles utiles au modele)
    age_ans,
    gender,
    segment,
    occupation,
    kyc_level,
    marital_status,
    preferred_channel,
    branch_type,

    -- Enrichissement Etape 0 (peut etre null si jointure manquante -- gere par preprocess_data)
    mobile_money_volume_mensuel_xof,
    bureau_score,
    nbi_estime_xof

from {{ ref('customer_360') }}
