-- Staging : 0 a N interactions par client (71% des clients en ont au moins une).
select
    interaction_id,
    customer_id,
    cast(interaction_datetime as timestamp) as interaction_datetime,
    channel,
    interaction_type,
    topic,
    sentiment,
    resolved_flag,
    resolution_time_hours,
    agent_team,
    notes
from {{ source('bronze', 'interactions') }}
