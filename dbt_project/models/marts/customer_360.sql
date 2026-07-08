-- Mart Gold : une ligne par client (140), vue complete = staging client +
-- 4 agregats intermediaires. REGLE CRITIQUE : uniquement des LEFT JOIN sur
-- customer_id -- un INNER JOIN perdrait les clients sans pret/reclamation/etc.
select
    c.customer_id,
    c.full_name,
    c.gender,
    c.date_of_birth,
    date_diff('year', c.date_of_birth, act.date_reference)     as age_ans,
    c.city,
    c.district,
    c.occupation,
    c.segment,
    c.monthly_income_xof,
    c.onboarding_date,
    date_diff('day', c.onboarding_date, act.date_reference)    as anciennete_jours,
    c.primary_branch_id,
    b.branch_name,
    b.branch_type,
    c.preferred_channel,
    c.mobile_app_active,
    c.internet_banking_active,
    c.mobile_money_linked,
    c.kyc_level,
    c.risk_band,
    c.marketing_opt_in,
    c.last_contact_date,
    c.marital_status,

    -- Position financiere (int_customer_accounts)
    acc.nb_comptes,
    acc.solde_total_xof,
    acc.solde_moyen_90j_xof,
    acc.plafond_decouvert_total_xof,
    acc.salaire_domicilie,
    acc.a_compte_actif,

    -- Activite transactionnelle (int_customer_activity)
    act.nb_transactions,
    act.montant_entrant_xof,
    act.montant_sortant_xof,
    act.derniere_txn_datetime,
    act.recence_jours,
    act.nb_txn_internationales,
    act.nb_txn_disputees,
    act.recence_jours > {{ var('churn_recency_seuil_jours') }} as churn_flag,

    -- Engagement (int_customer_engagement)
    eng.nb_interactions,
    eng.nb_interactions_negatives,
    eng.nb_interactions_resolues,
    eng.nb_reclamations,
    eng.nb_reclamations_ouvertes,
    eng.nb_reclamations_severes,
    eng.compensation_totale_xof,
    eng.nb_offres_recues,
    eng.nb_offres_acceptees,
    eng.taux_acceptation_offres_pct,
    eng.nb_canaux_digitaux_actifs,
    eng.score_digital,

    -- Credit (int_customer_credit)
    cr.nb_prets,
    cr.encours_pret_total_xof,
    cr.dpd_max,
    cr.a_pret_delinquant,
    cr.flag_risque_delinquance,
    cr.nb_cartes,
    cr.nb_cartes_actives,
    cr.depense_carte_90j_xof,

    act.date_reference as date_snapshot

from {{ ref('stg_customers') }} c
left join {{ ref('stg_branches') }}            b   on b.branch_id = c.primary_branch_id
left join {{ ref('int_customer_accounts') }}   acc on acc.customer_id = c.customer_id
left join {{ ref('int_customer_activity') }}   act on act.customer_id = c.customer_id
left join {{ ref('int_customer_engagement') }} eng on eng.customer_id = c.customer_id
left join {{ ref('int_customer_credit') }}     cr  on cr.customer_id = c.customer_id
