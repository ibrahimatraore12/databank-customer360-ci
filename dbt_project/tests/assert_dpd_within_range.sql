-- Test singulier (range) : days_past_due doit rester dans une plage plausible
-- (0 a 30 jours, borne haute observee dans le dataset). Toute ligne hors
-- plage est retournee comme echec.
select loan_id, days_past_due
from {{ ref('stg_loans') }}
where days_past_due < 0 or days_past_due > 30
