-- Staging : au plus 1 pret par client (24.3% des clients en ont un).
--
-- CONCEPT : Integrite referentielle. Un statut de pret doit etre coherent
-- avec son DPD (Days Past Due, jours de retard) -- "Current" contredit un
-- DPD>0 par definition. VERIFIE (pas suppose) sur le fichier source :
-- 8 des 34 prets sont incoherents avec la regle standard (0j=Current,
-- 1-15j=Watchlist, >15j=Delinquent) -- 6 marques 'Current' avec DPD entre
-- 5 et 10j, et 2 marques 'Watchlist' avec DPD=30j (devraient etre
-- 'Delinquent'). Ces incoherences sont normales dans des donnees brutes
-- -- le role de la couche Silver dbt est de les corriger, comme le
-- ferait un algorithme de scoring de risque qui recalcule le statut
-- quotidiennement selon les paiements recus. Voir notebooks/EDA_dataBank_CI.ipynb,
-- section 12, pour le detail du diagnostic.
--
-- CONCEPT: Referential integrity. A loan's status must match its DPD
-- (Days Past Due) -- VERIFIED (not assumed): 8 of the 34 source loans
-- are inconsistent with the standard rule. Raw-data inconsistencies like
-- this are normal -- the Silver layer's job is to fix them, mirroring a
-- daily risk-scoring recalculation.
--
-- status_source est conserve pour l'auditabilite (voir la valeur brute
-- telle que livree) ; status expose desormais la valeur RECALCULEE, seule
-- consommee par int_customer_credit.sql en aval.
select
    loan_id,
    customer_id,
    repayment_account_id,
    loan_type,
    cast(origination_date as date) as origination_date,
    principal_xof,
    interest_rate_pct,
    term_months,
    monthly_installment_xof,
    outstanding_balance_xof,
    days_past_due,
    status                              as status_source,
    case
        when days_past_due = 0                      then 'Current'
        when days_past_due between 1 and 15          then 'Watchlist'
        when days_past_due > 15                      then 'Delinquent'
        else status
    end                                  as status,
    purpose,
    collateral_flag,
    cast(next_due_date as date) as next_due_date
from {{ source('bronze', 'loans') }}
