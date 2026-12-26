select
    store_id,
    category_id,
    date_trunc('month', sold_on)::date as month,
    sum(quantity * unit_price)::decimal(14, 2) as revenue,
    sum(quantity)::bigint as quantity
from {{ source('raw', 'sales') }}
group by all
