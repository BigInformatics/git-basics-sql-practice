-- Practice query: summarize fictional program enrollment by status.
--
-- This query is intentionally simple so learners can practice small edits.

select
    enrollment_status,
    count(*) as participant_count
from analytics_practice.program_enrollment
group by enrollment_status
order by participant_count desc;
