-- Staging : 0 a N reclamations par client (30% des clients en ont au moins une).
-- closed_date est nullable (reclamations encore ouvertes) -- avertissement non bloquant.
select
    complaint_id,
    customer_id,
    cast(opened_date as date) as opened_date,
    cast(closed_date as date) as closed_date,
    category,
    severity,
    status,
    root_cause,
    compensation_xof,
    free_text
from {{ source('bronze', 'complaints') }}
