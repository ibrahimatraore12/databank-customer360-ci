-- Staging : score bureau de credit estime, genere par src/build_enriched_layer.py
-- (Etape 0b). Couvre les 140 reels + 400 synthetiques (540 lignes).
select
    customer_id,
    bureau_score,
    bureau_donnee_estimee
from {{ source('enriched', 'credit_bureau_enriched') }}
