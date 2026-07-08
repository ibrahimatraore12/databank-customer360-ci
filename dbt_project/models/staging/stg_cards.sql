-- Staging : 0 a N cartes par client (70% des clients en ont au moins une).
select
    card_id,
    customer_id,
    account_id,
    card_type,
    card_tier,
    network,
    cast(issue_date as date)  as issue_date,
    cast(expiry_date as date) as expiry_date,
    status,
    contactless_flag,
    ecommerce_enabled,
    monthly_spend_90d_xof
from {{ source('bronze', 'cards') }}
