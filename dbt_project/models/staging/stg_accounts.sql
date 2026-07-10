-- Staging : un compte peut appartenir a un client (0 ou 2 comptes/client).
--
-- CONCEPT : Integrite referentielle. salary_domiciled_flag est un flag
-- DECLARATIF (renseigne a l'ouverture du compte) qui peut devenir obsolete
-- ou errone -- la source de verite est la transaction salary_credit
-- elle-meme, observee dans les faits. On recalcule donc le flag a partir
-- de la presence reelle d'au moins une transaction salary_credit pour ce
-- client, plutot que de faire confiance au champ declaratif.
--
-- CONCEPT: Referential integrity. salary_domiciled_flag is a DECLARATIVE
-- field that can go stale or be wrong -- the source of truth is the
-- salary_credit transaction itself. We recompute the flag from actual
-- observed behavior instead of trusting the declarative field.
--
-- salary_domiciled_flag_source est conserve pour l'auditabilite.
with salaire_detecte as (
    select distinct customer_id
    from {{ ref('stg_transactions') }}
    where txn_type = 'salary_credit'
)
select
    a.account_id,
    a.customer_id,
    a.account_type,
    a.currency,
    cast(a.open_date as date) as open_date,
    a.status,
    a.branch_id,
    a.avg_balance_90d_xof,
    a.current_balance_xof,
    a.salary_domiciled_flag                as salary_domiciled_flag_source,
    (s.customer_id is not null)            as salary_domiciled_flag,
    a.overdraft_limit_xof
from {{ source('bronze', 'accounts') }} a
left join salaire_detecte s on s.customer_id = a.customer_id
