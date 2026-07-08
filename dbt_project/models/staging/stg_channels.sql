-- Staging : dimension canaux (reference pour stg_transactions.channel_id).
select
    channel_id,
    channel_name,
    channel_group,
    description
from {{ source('bronze', 'channels') }}
