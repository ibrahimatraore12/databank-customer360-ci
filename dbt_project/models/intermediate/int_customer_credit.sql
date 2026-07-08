-- Intermediate : exposition credit par client (Loans + Cards).
-- Au plus un pret par client dans ce dataset, mais l'agregation reste
-- defensive (group by) pour rester correcte si cette hypothese change.
with loans_agg as (
    select
        customer_id,
        count(*)                                                    as nb_prets,
        sum(outstanding_balance_xof)                                as encours_pret_total_xof,
        max(days_past_due)                                          as dpd_max,
        max(case when status = 'Delinquent' then 1 else 0 end) = 1  as a_pret_delinquant
    from {{ ref('stg_loans') }}
    group by customer_id
),
cards_agg as (
    select
        customer_id,
        count(*)                                                as nb_cartes,
        sum(case when status = 'Active' then 1 else 0 end)     as nb_cartes_actives,
        sum(monthly_spend_90d_xof)                              as depense_carte_90j_xof
    from {{ ref('stg_cards') }}
    group by customer_id
)
select
    c.customer_id,
    coalesce(l.nb_prets, 0)                    as nb_prets,
    coalesce(l.encours_pret_total_xof, 0)      as encours_pret_total_xof,
    l.dpd_max,
    coalesce(l.a_pret_delinquant, false)       as a_pret_delinquant,
    coalesce(l.dpd_max >= {{ var('delinquency_dpd_seuil') }}, false) as flag_risque_delinquance,

    coalesce(ca.nb_cartes, 0)                  as nb_cartes,
    coalesce(ca.nb_cartes_actives, 0)          as nb_cartes_actives,
    coalesce(ca.depense_carte_90j_xof, 0)      as depense_carte_90j_xof
from {{ ref('stg_customers') }} c
left join loans_agg l on l.customer_id = c.customer_id
left join cards_agg ca on ca.customer_id = c.customer_id
