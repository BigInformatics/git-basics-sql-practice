-- Practice query: count fictional clinic visits by month.
--
-- This file is for Git practice only. The table and field names are fictional.
-- Do not add connection strings, real data, or private system names.

select
    visit_month,
    count(*) as visit_count
from analytics_practice.visits
where visit_date >= date '2024-01-01'
group by visit_month
order by visit_month;
