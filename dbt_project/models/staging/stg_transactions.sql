-- Staging : grain 1 ligne = 1 transaction. channel_id est la cle vers stg_channels.
select
    txn_id,
    account_id,
    customer_id,
    cast(txn_datetime as timestamp) as txn_datetime,
    txn_type,
    channel_id,
    merchant_category,
    amount_xof,
    direction,
    counterparty_type,
    city,
    is_international,
    is_disputed
from {{ source('bronze', 'transactions') }}
