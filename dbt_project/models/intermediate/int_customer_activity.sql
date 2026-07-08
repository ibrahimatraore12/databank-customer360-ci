-- Intermediate : activite transactionnelle par client.
-- Le dataset est un instantane historique : la date de reference pour le
-- calcul de la recence est le max(txn_datetime) observe, pas la date du jour.
with reference as (
    select max(txn_datetime) as date_reference
    from {{ ref('stg_transactions') }}
),
agg as (
    select
        t.customer_id,
        count(*)                                                        as nb_transactions,
        sum(case when t.direction = 'IN' then t.amount_xof else 0 end)  as montant_entrant_xof,
        sum(case when t.direction = 'OUT' then t.amount_xof else 0 end) as montant_sortant_xof,
        max(t.txn_datetime)                                             as derniere_txn_datetime,
        sum(case when t.is_international then 1 else 0 end)            as nb_txn_internationales,
        sum(case when t.is_disputed then 1 else 0 end)                  as nb_txn_disputees
    from {{ ref('stg_transactions') }} t
    group by t.customer_id
)
select
    c.customer_id,
    coalesce(a.nb_transactions, 0)         as nb_transactions,
    coalesce(a.montant_entrant_xof, 0)     as montant_entrant_xof,
    coalesce(a.montant_sortant_xof, 0)     as montant_sortant_xof,
    a.derniere_txn_datetime,
    date_diff('day', a.derniere_txn_datetime, r.date_reference) as recence_jours,
    coalesce(a.nb_txn_internationales, 0)  as nb_txn_internationales,
    coalesce(a.nb_txn_disputees, 0)        as nb_txn_disputees,
    r.date_reference
from {{ ref('stg_customers') }} c
left join agg a on a.customer_id = c.customer_id
cross join reference r
