-- Test singulier (range) : la recence (jours depuis la derniere transaction)
-- ne peut pas etre negative. Toute ligne hors plage est retournee comme echec.
select customer_id, recence_jours
from {{ ref('int_customer_activity') }}
where recence_jours < 0
