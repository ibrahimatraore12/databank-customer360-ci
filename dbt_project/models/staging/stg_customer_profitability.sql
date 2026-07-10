-- Staging : NBI (Net Banking Income) estime, genere par src/build_enriched_layer.py
-- (Etape 0c). Couvre les 140 reels + 400 synthetiques (540 lignes).
-- Non demande nommement par le brief (qui ne liste que stg_synthetic_customers,
-- stg_mobile_money, stg_credit_bureau) mais necessaire : sans ce modele,
-- nbi_estime_xof resterait dans data/enriched/ sans jamais atteindre
-- customer_360.sql -- une omission, pas un choix.
--
-- segment et solde_moyen_90j_xof du fichier source ne sont PAS repris ici :
-- ce sont des colonnes de calcul intermediaire dans generate_profitability_data
-- (solde_moyen_90j_xof y est une SOMME sur les comptes, alors que
-- int_customer_accounts.solde_moyen_90j_xof est une MOYENNE -- 2 definitions
-- differentes du meme nom). Les exposer ici creerait une collision de nom
-- avec une valeur differente lors de l'union dans customer_360.sql.
select
    customer_id,
    nb_txn_annuel_estime,
    nbi_estime_xof,
    nbi_donnee_estimee
from {{ source('enriched', 'customer_profitability') }}
