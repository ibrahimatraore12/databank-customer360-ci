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
),
-- Fenetres glissantes 0-90j / 91-180j (vs date_reference), utilisees par
-- nb_txn_90j et tendance_3m -- ces 2 colonnes alimentent la regle
-- churn_flag enrichie de customer_360.sql (voir Etape 1 du brief).
-- Rolling 0-90d / 91-180d windows (vs date_reference), used by nb_txn_90j
-- and tendance_3m -- both feed the enriched churn_flag rule.
--
-- POURQUOI 90j ET NON 30j : avec ~31.5 transactions/client sur ~699 jours
-- d'historique (soit ~1.35 transaction par fenetre de 30j en moyenne), un
-- decoupage mensuel est trop clairsem -- un client normalement actif peut
-- avoir 1 transaction un mois et 3 le mois suivant par pur hasard
-- (variance de Poisson), ce qui declencherait un faux signal BAISSE/HAUSSE.
-- Un essai a 30j a fait grimper le taux de churn a 19.3% sur les 140
-- clients reels (vs 8-12% attendu), avec 20/140 clients marques
-- uniquement par du bruit sur ce critere. Passer a des fenetres de 90j
-- (~4 transactions en moyenne, deja plus stable) + une garde sur le volume
-- minimum (voir CASE ci-dessous) ramene le taux a un niveau credible.
-- WHY 90d NOT 30d: with only ~1.35 txn/customer per 30-day window on
-- average, monthly bucketing is too sparse and trips false trend signals
-- from pure Poisson noise. A first attempt at 30d pushed the real-customer
-- churn rate to 19.3% (vs the 8-12% expected), with 20/140 customers
-- flagged by noise alone on this criterion. 90-day windows (~4 txn avg)
-- plus a minimum-volume guard bring the rate back to a credible level.
fenetres as (
    select
        t.customer_id,
        sum(case when date_diff('day', t.txn_datetime, r.date_reference) <= 90 then 1 else 0 end)
                                                                           as nb_txn_90j,
        sum(case when date_diff('day', t.txn_datetime, r.date_reference) between 91 and 180 then 1 else 0 end)
                                                                           as nb_txn_bucket_ancien,
        sum(case when date_diff('day', t.txn_datetime, r.date_reference) <= 90 then 1 else 0 end)
                                                                           as nb_txn_bucket_recent
    from {{ ref('stg_transactions') }} t
    cross join reference r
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
    coalesce(f.nb_txn_90j, 0)              as nb_txn_90j,

    -- tendance_3m : compare le rythme transactionnel des 90 derniers jours
    -- aux 90 jours precedents (j-91 a j-180). Garde de volume minimum
    -- (somme des 2 fenetres >= 4) : sous ce seuil, le bruit d'echantillonnage
    -- domine le signal sur un dataset de cette taille -- on declare STABLE
    -- par defaut plutot que de sur-interpreter 1 ou 2 transactions.
    -- tendance_3m: compares the last 90 days' pace to the prior 90 days
    -- (d-91 to d-180). Minimum-volume guard (sum of both windows >= 4):
    -- below that, sampling noise dominates the signal -- default to STABLE
    -- rather than over-interpreting 1-2 transactions.
    case
        when coalesce(f.nb_txn_bucket_ancien, 0) + coalesce(f.nb_txn_bucket_recent, 0) < 4 then 'STABLE'
        when f.nb_txn_bucket_recent < f.nb_txn_bucket_ancien * 0.7 then 'BAISSE'
        when f.nb_txn_bucket_recent > f.nb_txn_bucket_ancien * 1.3 then 'HAUSSE'
        else 'STABLE'
    end as tendance_3m,

    r.date_reference
from {{ ref('stg_customers') }} c
left join agg a on a.customer_id = c.customer_id
left join fenetres f on f.customer_id = c.customer_id
cross join reference r
