-- Intermediate : engagement client (interactions, reclamations, offres) et
-- score d'adoption digitale, agreges depuis les tables 0-a-N liees au client.
with interactions_agg as (
    select
        customer_id,
        count(*)                                                          as nb_interactions,
        sum(case when sentiment = 'Negative' then 1 else 0 end)           as nb_interactions_negatives,
        sum(case when resolved_flag then 1 else 0 end)                    as nb_interactions_resolues
    from {{ ref('stg_interactions') }}
    group by customer_id
),
complaints_agg as (
    select
        customer_id,
        count(*)                                             as nb_reclamations,
        sum(case when status = 'Open' then 1 else 0 end)     as nb_reclamations_ouvertes,
        sum(case when severity = 'High' then 1 else 0 end)   as nb_reclamations_severes,
        sum(compensation_xof)                                as compensation_totale_xof
    from {{ ref('stg_complaints') }}
    group by customer_id
),
offers_agg as (
    select
        customer_id,
        count(*)                                             as nb_offres_recues,
        sum(case when accepted_flag then 1 else 0 end)       as nb_offres_acceptees
    from {{ ref('stg_offers') }}
    group by customer_id
)
select
    c.customer_id,

    coalesce(i.nb_interactions, 0)           as nb_interactions,
    coalesce(i.nb_interactions_negatives, 0) as nb_interactions_negatives,
    coalesce(i.nb_interactions_resolues, 0)  as nb_interactions_resolues,

    coalesce(co.nb_reclamations, 0)          as nb_reclamations,
    coalesce(co.nb_reclamations_ouvertes, 0) as nb_reclamations_ouvertes,
    coalesce(co.nb_reclamations_severes, 0)  as nb_reclamations_severes,
    coalesce(co.compensation_totale_xof, 0)  as compensation_totale_xof,

    coalesce(o.nb_offres_recues, 0)          as nb_offres_recues,
    coalesce(o.nb_offres_acceptees, 0)       as nb_offres_acceptees,
    case
        when coalesce(o.nb_offres_recues, 0) = 0 then null
        else round(o.nb_offres_acceptees * 100.0 / o.nb_offres_recues, 1)
    end as taux_acceptation_offres_pct,

    -- Score digital : nb de canaux digitaux actifs (0 a 3) -> 0/33/66/99
    (
        case when c.mobile_app_active then 1 else 0 end
        + case when c.internet_banking_active then 1 else 0 end
        + case when c.mobile_money_linked then 1 else 0 end
    ) as nb_canaux_digitaux_actifs,
    case
        (
            case when c.mobile_app_active then 1 else 0 end
            + case when c.internet_banking_active then 1 else 0 end
            + case when c.mobile_money_linked then 1 else 0 end
        )
        when 0 then {{ var('score_digital_seuils', [0, 33, 66, 99])[0] }}
        when 1 then {{ var('score_digital_seuils', [0, 33, 66, 99])[1] }}
        when 2 then {{ var('score_digital_seuils', [0, 33, 66, 99])[2] }}
        when 3 then {{ var('score_digital_seuils', [0, 33, 66, 99])[3] }}
    end as score_digital

from {{ ref('stg_customers') }} c
left join interactions_agg i on i.customer_id = c.customer_id
left join complaints_agg co on co.customer_id = c.customer_id
left join offers_agg o on o.customer_id = c.customer_id
