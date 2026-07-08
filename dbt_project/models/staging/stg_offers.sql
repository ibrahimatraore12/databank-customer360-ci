-- Staging : 0 a N offres par client (93% des clients en ont recu au moins une).
select
    offer_id,
    customer_id,
    cast(offer_date as date) as offer_date,
    offer_type,
    channel,
    accepted_flag,
    product_target,
    expected_value_xof
from {{ source('bronze', 'offers') }}
