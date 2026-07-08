-- Intermediate : position financiere par client, agregee depuis stg_accounts.
-- LEFT JOIN depuis stg_customers pour conserver les 140 clients (certains
-- n'ont qu'un seul compte, aucun n'en a zero d'apres le contrat de donnees).
with agg as (
    select
        customer_id,
        count(*)                                                   as nb_comptes,
        sum(current_balance_xof)                                   as solde_total_xof,
        avg(avg_balance_90d_xof)                                   as solde_moyen_90j_xof,
        sum(overdraft_limit_xof)                                   as plafond_decouvert_total_xof,
        max(case when salary_domiciled_flag then 1 else 0 end) = 1 as salaire_domicilie,
        max(case when status = 'Open' then 1 else 0 end) = 1       as a_compte_actif
    from {{ ref('stg_accounts') }}
    group by customer_id
)
select
    c.customer_id,
    coalesce(a.nb_comptes, 0)                  as nb_comptes,
    coalesce(a.solde_total_xof, 0)              as solde_total_xof,
    a.solde_moyen_90j_xof,
    coalesce(a.plafond_decouvert_total_xof, 0)  as plafond_decouvert_total_xof,
    coalesce(a.salaire_domicilie, false)        as salaire_domicilie,
    coalesce(a.a_compte_actif, false)           as a_compte_actif
from {{ ref('stg_customers') }} c
left join agg a on a.customer_id = c.customer_id
