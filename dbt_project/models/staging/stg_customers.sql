-- Staging : une ligne par client, types normalises. risk_band est la source
-- de verite (recuperee ici, jamais recalculee en aval).
select
    customer_id,
    full_name,
    gender,
    cast(date_of_birth as date)        as date_of_birth,
    city,
    district,
    occupation,
    segment,
    monthly_income_xof,
    cast(onboarding_date as date)      as onboarding_date,
    primary_branch_id,
    preferred_channel,
    mobile_app_active,
    internet_banking_active,
    mobile_money_linked,
    kyc_level,
    risk_band,
    marketing_opt_in,
    cast(last_contact_date as date)    as last_contact_date,
    marital_status
from {{ source('bronze', 'customers') }}
