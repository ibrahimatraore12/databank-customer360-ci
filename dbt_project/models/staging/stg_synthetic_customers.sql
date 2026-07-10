-- Staging : les 400 clients synthetiques (src/synthetic_data_generator.py,
-- Etape 0d), DEJA au grain client avec features agregees pre-calculees en
-- Python (miroir documente des modeles int_customer_* -- voir le
-- docstring de _completer_agregats_depuis_sheets). Schema aligne colonne
-- par colonne sur la sortie de customer_360.sql pour permettre un UNION
-- ALL direct, sans jointure supplementaire.
select
    customer_id,
    full_name,
    gender,
    cast(date_of_birth as date)        as date_of_birth,
    age_ans,
    city,
    district,
    occupation,
    segment,
    monthly_income_xof,
    cast(onboarding_date as date)      as onboarding_date,
    anciennete_jours,
    primary_branch_id,
    branch_name,
    branch_type,
    preferred_channel,
    mobile_app_active,
    internet_banking_active,
    mobile_money_linked,
    kyc_level,
    risk_band,
    marketing_opt_in,
    cast(last_contact_date as date)    as last_contact_date,
    marital_status,

    nb_comptes,
    solde_total_xof,
    solde_moyen_90j_xof,
    plafond_decouvert_total_xof,
    salaire_domicilie                  as salaire_domicilie,
    a_compte_actif,

    nb_transactions,
    montant_entrant_xof,
    montant_sortant_xof,
    cast(derniere_txn_datetime as timestamp) as derniere_txn_datetime,
    recence_jours,
    nb_txn_internationales,
    nb_txn_disputees,
    nb_txn_90j,
    tendance_3m,

    nb_interactions,
    nb_interactions_negatives,
    nb_interactions_resolues,
    nb_reclamations,
    nb_reclamations_ouvertes,
    nb_reclamations_severes,
    compensation_totale_xof,
    nb_offres_recues,
    nb_offres_acceptees,
    taux_acceptation_offres_pct,
    nb_canaux_digitaux_actifs,
    score_digital,

    nb_prets,
    encours_pret_total_xof,
    dpd_max,
    a_pret_delinquant,
    flag_risque_delinquance,
    nb_cartes,
    nb_cartes_actives,
    -- depense_carte_90j_xof non genere pour le synthetique (pas critique
    -- pour le churn ML, non utilise par aucune regle NBA) -- NULL explicite
    -- plutot qu'une valeur inventee sans base.
    cast(null as bigint)               as depense_carte_90j_xof,

    cast(date_snapshot as date)        as date_snapshot,
    nb_produits_total,
    is_synthetic
from {{ source('enriched', 'synthetic_customers') }}
