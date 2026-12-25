-- The grid needs exactly one actual per store, category and month.
select store_id, category_id, month
from {{ ref('monthly_sales') }}
group by all
having count(*) > 1
