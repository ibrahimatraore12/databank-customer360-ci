-- Staging : volume Mobile Money estime, genere par src/build_enriched_layer.py
-- (Etape 0a). Couvre les 140 reels + 400 synthetiques (540 lignes).
select
    customer_id,
    mobile_money_provider,
    mobile_money_volume_mensuel_xof,
    mm_donnee_estimee
from {{ source('enriched', 'mobile_money_enriched') }}
