-- Mart Gold : rollup portefeuille par segment declaratif (Mass/Premier/Youth/Affluent).
-- Alimente la page 01_portfolio du dashboard.
select
    segment,
    count(*)                                              as nb_clients,
    round(avg(monthly_income_xof), 0)                     as revenu_moyen_xof,
    round(avg(solde_total_xof), 0)                        as solde_moyen_xof,
    round(100.0 * sum(case when churn_flag then 1 else 0 end) / count(*), 1)
                                                           as taux_churn_pct,
    round(100.0 * sum(case when flag_risque_delinquance then 1 else 0 end) / count(*), 1)
                                                           as taux_delinquance_pct,
    round(avg(score_digital), 0)                          as score_digital_moyen,
    round(avg(nb_reclamations), 1)                        as reclamations_moyennes,
    round(100.0 * sum(case when nb_reclamations > 0 then 1 else 0 end) / count(*), 1)
                                                           as taux_clients_avec_reclamation_pct,
    round(avg(nb_offres_acceptees), 1)                    as offres_acceptees_moyennes
from {{ ref('customer_360') }}
group by segment
order by nb_clients desc
