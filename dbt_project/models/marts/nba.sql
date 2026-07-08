-- Mart Gold : Next Best Action, une recommandation prioritaire par client.
-- Moteur a regles (priorite decroissante) -- alimente la page 05_crosssell.
select
    customer_id,
    segment,
    risk_band,
    churn_flag,
    flag_risque_delinquance,
    nb_reclamations_ouvertes,
    nb_canaux_digitaux_actifs,
    nb_prets,
    nb_cartes,
    taux_acceptation_offres_pct,

    case
        when flag_risque_delinquance                                  then 1
        when nb_reclamations_ouvertes > 0                              then 2
        when churn_flag and a_compte_actif                            then 3
        when nb_canaux_digitaux_actifs = 0                             then 4
        when nb_prets = 0 and solde_moyen_90j_xof > monthly_income_xof then 5
        when nb_cartes = 0                                             then 6
        when taux_acceptation_offres_pct >= 50                         then 7
        else 8
    end as priorite,

    case
        when flag_risque_delinquance
            then 'Recouvrement : contacter pour un plan de remboursement (DPD >= 15j)'
        when nb_reclamations_ouvertes > 0
            then 'Service client : resoudre la reclamation ouverte en priorite'
        when churn_flag and a_compte_actif
            then 'Retention : appel proactif + offre de reactivation (inactif > 60j)'
        when nb_canaux_digitaux_actifs = 0
            then 'Onboarding digital : activer mobile banking ou internet banking'
        when nb_prets = 0 and solde_moyen_90j_xof > monthly_income_xof
            then 'Cross-sell credit : proposer un pret personnel (epargne disponible)'
        when nb_cartes = 0
            then 'Cross-sell carte : proposer une carte bancaire'
        when taux_acceptation_offres_pct >= 50
            then 'Cross-sell : client receptif, prioriser la prochaine offre produit'
        else 'Maintenir la relation : aucune action prioritaire identifiee'
    end as action_recommandee

from {{ ref('customer_360') }}
