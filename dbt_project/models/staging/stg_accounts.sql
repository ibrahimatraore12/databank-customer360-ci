-- Staging : un compte peut appartenir a un client (0 ou 2 comptes/client).
select
    account_id,
    customer_id,
    account_type,
    currency,
    cast(open_date as date) as open_date,
    status,
    branch_id,
    avg_balance_90d_xof,
    current_balance_xof,
    salary_domiciled_flag,
    overdraft_limit_xof
from {{ source('bronze', 'accounts') }}
