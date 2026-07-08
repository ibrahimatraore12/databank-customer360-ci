-- Test singulier (rowcount) : customer_360 doit toujours contenir exactement
-- 140 clients. Retourne une ligne (=echec) si ce n'est pas le cas.
select count(*) as nb_lignes
from {{ ref('customer_360') }}
having count(*) <> 140
