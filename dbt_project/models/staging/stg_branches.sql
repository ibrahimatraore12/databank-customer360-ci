-- Staging : dimension agences.
select
    branch_id,
    branch_name,
    city,
    district,
    branch_type
from {{ source('bronze', 'branches') }}
