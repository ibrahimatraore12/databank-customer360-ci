-- Test singulier (rowcount) : customer_360 doit toujours contenir exactement
-- 540 clients (140 reels + 400 synthetiques, Etape 0/2). Retourne une ligne
-- (=echec) si ce n'est pas le cas. Complete par une 2e assertion : le sous-
-- total is_synthetic=false doit rester a 140 -- si ce nombre bouge, c'est
-- que le pipeline REEL a change (bug), pas la couche synthetique.
select count(*) as nb_lignes
from {{ ref('customer_360') }}
having count(*) <> 540
   or sum(case when not is_synthetic then 1 else 0 end) <> 140
