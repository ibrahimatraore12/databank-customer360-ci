-- Mart Gold : une ligne par client, 140 REELS + 400 SYNTHETIQUES = 540
-- (Etape 2). REGLE CRITIQUE : uniquement des LEFT JOIN sur customer_id --
-- un INNER JOIN perdrait des clients sans pret/reclamation/etc.
--
-- Structure en 4 temps :
--   1. reel        : 140 clients reels, via les 4 modeles int_customer_*
--   2. synthetique : 400 clients, deja au grain client (Etape 0d)
--   3. combine     : UNION ALL BY NAME des deux -- BY NAME (pas la
--      position) car reel/synthetique sont construits par des chemins
--      differents (SQL vs Python) ; un UNION positionnel classique
--      casserait silencieusement si l'ordre des colonnes divergeait un
--      jour dans l'un des deux fichiers, sans erreur visible avant
--      production. BY NAME echoue explicitement si un nom de colonne
--      manque des deux cotes -- fail-fast plutot que silent-wrong.
--   4. select final : jointure des 3 enrichissements Etape 0 (Mobile
--      Money, Credit Bureau, NBI), qui couvrent DEJA les 540 clients
--      (voir src/build_enriched_layer.py).
with reel as (
    select
        c.customer_id,
        c.full_name,
        c.gender,
        c.date_of_birth,
        date_diff('year', c.date_of_birth, act.date_reference)     as age_ans,
        c.city,
        c.district,
        c.occupation,
        c.segment,
        c.monthly_income_xof,
        c.onboarding_date,
        date_diff('day', c.onboarding_date, act.date_reference)    as anciennete_jours,
        c.primary_branch_id,
        b.branch_name,
        b.branch_type,
        c.preferred_channel,
        c.mobile_app_active,
        c.internet_banking_active,
        c.mobile_money_linked,
        c.kyc_level,
        c.risk_band,
        c.marketing_opt_in,
        c.last_contact_date,
        c.marital_status,

        -- Position financiere (int_customer_accounts)
        acc.nb_comptes,
        acc.solde_total_xof,
        acc.solde_moyen_90j_xof,
        acc.plafond_decouvert_total_xof,
        acc.salaire_domicilie,
        acc.a_compte_actif,

        -- Activite transactionnelle (int_customer_activity)
        act.nb_transactions,
        act.montant_entrant_xof,
        act.montant_sortant_xof,
        act.derniere_txn_datetime,
        act.recence_jours,
        act.nb_txn_internationales,
        act.nb_txn_disputees,
        act.nb_txn_90j,
        act.tendance_3m,

        -- Engagement (int_customer_engagement)
        eng.nb_interactions,
        eng.nb_interactions_negatives,
        eng.nb_interactions_resolues,
        eng.nb_reclamations,
        eng.nb_reclamations_ouvertes,
        eng.nb_reclamations_severes,
        eng.compensation_totale_xof,
        eng.nb_offres_recues,
        eng.nb_offres_acceptees,
        eng.taux_acceptation_offres_pct,
        eng.nb_canaux_digitaux_actifs,
        eng.score_digital,

        -- Credit (int_customer_credit)
        cr.nb_prets,
        cr.encours_pret_total_xof,
        cr.dpd_max,
        cr.a_pret_delinquant,
        cr.flag_risque_delinquance,
        cr.nb_cartes,
        cr.nb_cartes_actives,
        cr.depense_carte_90j_xof,

        -- nb_produits_total : absent des modeles int_customer_* (ajoute a
        -- cette Etape 2 uniquement pour ce total agrege, consomme par ML).
        coalesce(acc.nb_comptes, 0) + coalesce(cr.nb_cartes, 0) + coalesce(cr.nb_prets, 0)
                                                                     as nb_produits_total,

        act.date_reference as date_snapshot,
        false as is_synthetic

    from {{ ref('stg_customers') }} c
    left join {{ ref('stg_branches') }}            b   on b.branch_id = c.primary_branch_id
    left join {{ ref('int_customer_accounts') }}   acc on acc.customer_id = c.customer_id
    left join {{ ref('int_customer_activity') }}   act on act.customer_id = c.customer_id
    left join {{ ref('int_customer_engagement') }} eng on eng.customer_id = c.customer_id
    left join {{ ref('int_customer_credit') }}     cr  on cr.customer_id = c.customer_id
),

synthetique as (
    select * from {{ ref('stg_synthetic_customers') }}
),

-- POURQUOI ENRICHIR LE LABEL churn_flag (applique IDENTIQUEMENT aux 2
-- populations -- un seul Semantic Layer, une seule definition) :
-- Le label simple (recence > 60j seul) ne capture que ~3.6% de churners
-- sur les 140 clients reels -- trop peu pour qu'un modele supervise
-- apprenne quoi que ce soit (voir Etape 0). Un taux realiste en banque de
-- detail CI est 8-12% (BCEAO 2023). Les 4 criteres combines representent
-- des signaux comportementaux distincts et valides dans la litterature
-- bancaire :
--   1. Inactivite prolongee            (recence_jours > 60)
--   2. Insatisfaction cumulee          (>= 2 reclamations ouvertes)
--   3. Desengagement progressif        (tendance en BAISSE + 30j inactif)
--   4. Hibernation bancaire            (zero digital + client ancien + peu actif)
-- ALTERNATIVE ECARTEE : garder le seul critere recence>60j -- ecarte car
-- il ignore des clients clairement a risque (ex : 3 reclamations
-- ouvertes non resolues mais actif la semaine derniere) qu'un conseiller
-- identifierait immediatement comme prioritaires.
combine as (
    select *,
        (
            recence_jours > {{ var('churn_recency_seuil_jours') }}
            or nb_reclamations_ouvertes >= {{ var('churn_reclamations_ouvertes_seuil') }}
            or (tendance_3m = 'BAISSE' and recence_jours > {{ var('churn_recence_tendance_seuil_jours') }})
            or (
                score_digital = 0
                and anciennete_jours > {{ var('churn_anciennete_hibernation_seuil_jours') }}
                and nb_txn_90j < {{ var('churn_nb_txn_90j_hibernation_seuil') }}
            )
        ) as churn_flag
    from reel
    union all by name
    select *,
        (
            recence_jours > {{ var('churn_recency_seuil_jours') }}
            or nb_reclamations_ouvertes >= {{ var('churn_reclamations_ouvertes_seuil') }}
            or (tendance_3m = 'BAISSE' and recence_jours > {{ var('churn_recence_tendance_seuil_jours') }})
            or (
                score_digital = 0
                and anciennete_jours > {{ var('churn_anciennete_hibernation_seuil_jours') }}
                and nb_txn_90j < {{ var('churn_nb_txn_90j_hibernation_seuil') }}
            )
        ) as churn_flag
    from synthetique
)

select
    combine.*,

    -- Enrichissement Etape 0 -- couvre deja les 540 clients (reel + synthetique)
    mm.mobile_money_provider,
    mm.mobile_money_volume_mensuel_xof,
    mm.mm_donnee_estimee,
    cb.bureau_score,
    cb.bureau_donnee_estimee,
    pr.nb_txn_annuel_estime,
    pr.nbi_estime_xof,
    pr.nbi_donnee_estimee,

    -- =================================================================
    -- ONTOLOGIE (Etape 3) -- 5 classes INFEREES, pas des colonnes brutes.
    -- CONCEPT : une ontologie combine plusieurs regles pour creer un
    -- concept metier riche ("HIGH_VALUE_AT_RISK" n'existe dans aucune
    -- table source -- c'est une INFERENCE : SI client VIP ET signe de
    -- depart ALORS risque eleve). Materialisees ici, une seule fois,
    -- interrogeables par le dashboard, le CRM ou un client MCP sans
    -- recalcul -- c'est le principe Semantic Layer applique a des
    -- concepts composites plutot qu'a des metriques simples.
    -- =================================================================

    -- CLASSE ONTOLOGIQUE : HIGH_VALUE_AT_RISK
    -- DEFINITION METIER : client VIP (Premier/Affluent) montrant un signal de depart
    -- REGLE D'INFERENCE : segment Premier/Affluent ET (churn_flag=True OU reclamation ouverte)
    -- ACTION RECOMMANDEE : contact conseiller senior sous 48h
    -- VALEUR BUSINESS : ces 2 segments concentrent l'essentiel du NBI du portefeuille
    --   (voir docs/model_comparison.md pour le chiffre exact mesure)
    -- EQUIVALENT CRM : tag "Client Prioritaire Retention"
    (
        combine.segment in ('Premier', 'Affluent')
        and (combine.churn_flag or combine.nb_reclamations_ouvertes > 0)
    ) as is_high_value_at_risk,

    -- CLASSE ONTOLOGIQUE : DIGITALLY_DORMANT_SALARY
    -- DEFINITION METIER : client fidele (salaire domicilie = engagement
    --   structurel fort) mais totalement absent du digital -- relation
    --   stable, canal de service sous-exploite.
    -- REGLE D'INFERENCE : salaire_domicilie=True ET score_digital=0
    -- ACTION RECOMMANDEE : campagne d'activation mobile app / internet banking sous 30j
    -- VALEUR BUSINESS : reduit le cout de service (canal digital moins cher
    --   que l'agence) sur une base de clients deja fidelisee -- gain
    --   d'efficience, pas de risque de perte (contrairement a HIGH_VALUE_AT_RISK)
    -- EQUIVALENT CRM : tag "Cible Onboarding Digital"
    (combine.salaire_domicilie and combine.score_digital = 0) as is_digitally_dormant_salary,

    -- CLASSE ONTOLOGIQUE : COMPLAINTS_DRIVEN_CHURN_RISK
    -- DEFINITION METIER : client dont le risque de depart est CAUSE par une
    --   insatisfaction identifiee (pas juste de l'inactivite silencieuse)
    -- REGLE D'INFERENCE : >=1 reclamation ouverte ET (churn_flag=True OU tendance en BAISSE)
    -- ACTION RECOMMANDEE : resolution prioritaire de la reclamation + suivi J+7
    -- VALEUR BUSINESS : ce segment est actionnable (la cause est connue et
    --   corrigible), contrairement au churn "silencieux" -- ROI de retention plus eleve
    -- EQUIVALENT CRM : tag "Reclamation a Impact Retention"
    (
        combine.nb_reclamations_ouvertes >= 1
        and (combine.churn_flag or combine.tendance_3m = 'BAISSE')
    ) as is_complaints_driven_churn_risk,

    -- CLASSE ONTOLOGIQUE : CROSS_SELL_PRIME_TARGET
    -- DEFINITION METIER : client stable avec epargne disponible et sans
    --   credit -- profil ideal pour un premier produit de credit
    -- REGLE D'INFERENCE : nb_prets=0 ET solde_moyen_90j_xof > monthly_income_xof
    --   ET NOT churn_flag (on ne fait pas de cross-sell a un client qui part)
    -- ACTION RECOMMANDEE : proposition pret personnel ou produit d'epargne premium
    -- VALEUR BUSINESS : nouveau produit sur base installee, cout d'acquisition quasi nul
    -- EQUIVALENT CRM : tag "Opportunite Credit"
    (
        combine.nb_prets = 0
        and combine.solde_moyen_90j_xof > combine.monthly_income_xof
        and not combine.churn_flag
    ) as is_cross_sell_prime_target,

    -- CLASSE ONTOLOGIQUE : SALARY_UPSELL_OPPORTUNITY
    -- DEFINITION METIER : client actif et engage, mais dont le salaire n'est
    --   PAS encore domicilie -- la relation bancaire est incomplete
    -- REGLE D'INFERENCE : salaire_domicilie=False ET nb_txn_90j >= 5
    --   (client clairement actif -- exclut les comptes dormants ou etudiants sans revenu stable)
    -- ACTION RECOMMANDEE : offre de domiciliation salaire (avantages tarifaires, decouvert preferentiel)
    -- VALEUR BUSINESS : la domiciliation salaire augmente structurellement le
    --   NBI (solde moyen plus eleve, cross-sell facilite) et la retention
    -- EQUIVALENT CRM : tag "Opportunite Domiciliation"
    (not combine.salaire_domicilie and combine.nb_txn_90j >= 5) as is_salary_upsell_opportunity

from combine
left join {{ ref('stg_mobile_money') }}            mm on mm.customer_id = combine.customer_id
left join {{ ref('stg_credit_bureau') }}           cb on cb.customer_id = combine.customer_id
left join {{ ref('stg_customer_profitability') }}  pr on pr.customer_id = combine.customer_id
