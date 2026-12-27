-- zippto night owl analysis (duckdb sql)
-- run from the folder containing the raw csv files.

-- load raw tables
create or replace table raw_orders as select * from read_csv_auto('orders.csv');
create or replace table customers as select * from read_csv_auto('customers.csv');
create or replace table stores as select * from read_csv_auto('stores.csv');
create or replace table experiment_assignment as select * from read_csv_auto('experiment_assignment.csv');
create or replace table cost_rider_by_hour as select * from read_csv_auto('cost_rider_by_hour.csv');


-- step 1: fix city variants, strip '-r' off refund ids, and convert legacy_pos utc -> ist
-- note: timestamp shift has to happen before tagging night hours or launch date
create or replace view orders_std as
select
    lower(order_id) as order_id,
    replace(lower(order_id), '-r', '') as base_order_id,
    customer_id,
    store_id,
    rider_id,
    case lower(trim(city))
        when 'bengaluru' then 'bengaluru'
        when 'bangalore' then 'bengaluru'
        when 'blr' then 'bengaluru'
        when 'mumbai' then 'mumbai'
        when 'bombay' then 'mumbai'
        when 'gurugram' then 'gurugram'
        when 'gurgaon' then 'gurugram'
        when 'hyderabad' then 'hyderabad'
        when 'hyd' then 'hyderabad'
        else lower(trim(city))
    end as city,
    created_at as raw_created_at,
    source_system,
    cast(replace(replace(lower(cast(created_at as varchar)), 't', ' '), 'z', '') as timestamp)
        + case when source_system = 'legacy_pos' then interval 330 minute else interval 0 minute end
        as created_at_ist,
    lower(status) as status,
    cast(gmv as double) as gmv,
    cast(discount as double) as discount,
    cast(delivery_fee as double) as delivery_fee,
    coalesce(nullif(lower(trim(promo_code)), ''), 'none') as promo_code,
    cast(promised_minutes as double) as promised_minutes,
    cast(delivered_minutes as double) as delivered_minutes,
    cast(is_test as boolean) as is_test
from raw_orders;


-- step 2: deduplicate on order_id after standardization
-- simple distinct misses cross-system / spelling duplicates; keeping 'app' over 'legacy_pos'
create or replace view orders_dedup as
select * exclude (rn)
from (
    select
        *,
        row_number() over (
            partition by order_id
            order by case when source_system = 'app' then 0 else 1 end, raw_created_at
        ) as rn
    from orders_std
)
where rn = 1;


-- step 3: clean delivered orders (excludes test & cancelled) with cost + experiment joins
create or replace view clean_delivered as
select
    o.*,
    date_trunc('day', o.created_at_ist)::date as order_date_ist,
    extract(hour from o.created_at_ist)::int as order_hour_ist,
    case
        when extract(hour from o.created_at_ist) < 4 then '00-04 night'
        when extract(hour from o.created_at_ist) < 6 then '04-06 early morning'
        when extract(hour from o.created_at_ist) < 12 then '06-12 morning'
        when extract(hour from o.created_at_ist) < 18 then '12-18 afternoon'
        when extract(hour from o.created_at_ist) < 22 then '18-22 evening peak'
        else '22-24 late evening'
    end as hour_band,
    case when extract(hour from o.created_at_ist) < 4 then 'night' else 'day' end as time_band,
    (o.created_at_ist >= timestamp '2026-09-28 00:00:00') as since_launch,
    floor(date_diff('day', date '2026-08-03', date_trunc('day', o.created_at_ist)::date) / 7)::int + 1 as week_num,
    s.night_enabled,
    r.rider_cost_per_order,
    e.experiment_group,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) as net_revenue,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - 7.0) as var_cm
from orders_dedup o
left join stores s on o.store_id = s.store_id
left join cost_rider_by_hour r on extract(hour from o.created_at_ist)::int = r.hour
left join experiment_assignment e on o.customer_id = e.customer_id
where o.status = 'delivered'
  and not o.is_test;


-- step 4: link refund rows back to their parent delivered order via base_order_id
-- joining on parent order keeps refunds in the same launch/night bucket and avoids nov 23 spillover
create or replace view clean_refunds as
select
    rf.order_id as refund_order_id,
    rf.base_order_id as order_id,
    rf.gmv as refund_gmv,
    d.city,
    d.time_band,
    d.since_launch,
    d.week_num
from orders_dedup rf
join clean_delivered d on rf.base_order_id = d.order_id
where rf.status = 'refunded'
  and not rf.is_test;


-- quick row-count check across cleaning stages
select 'raw' as stage, count(*) as rows from raw_orders
union all select 'deduped', count(*) from orders_dedup
union all select 'non_test', count(*) from orders_dedup where not is_test
union all select 'non_cancelled', count(*) from orders_dedup where not is_test and status <> 'cancelled'
union all select 'clean_delivered', count(*) from clean_delivered
union all select 'clean_refunds', count(*) from clean_refunds;


-- ---------------------------------------------------------------------------
-- the 12 business questions
-- ---------------------------------------------------------------------------

-- q1: clean delivered orders (all 16 weeks) -> 316,981
select count(*) as delivered_orders
from clean_delivered;


-- q2: net gmv by city since launch, ranked
with gmv_city as (
    select city, sum(gmv) as gross_gmv
    from clean_delivered
    where since_launch
    group by city
),
ref_city as (
    select city, sum(refund_gmv) as refund_gmv
    from clean_refunds
    where since_launch
    group by city
)
select
    rank() over (order by g.gross_gmv + coalesce(r.refund_gmv, 0) desc) as city_rank,
    g.city,
    round(g.gross_gmv, 2) as gross_gmv,
    round(coalesce(r.refund_gmv, 0), 2) as refunds,
    round(g.gross_gmv + coalesce(r.refund_gmv, 0), 2) as net_gmv
from gmv_city g
left join ref_city r on g.city = r.city
order by city_rank;


-- q3: night order share since launch -> 16.8904%
select
    count(*) as total_orders,
    sum(case when time_band = 'night' then 1 else 0 end) as night_orders,
    round(100.0 * avg(case when time_band = 'night' then 1.0 else 0.0 end), 4) as night_share_pct
from clean_delivered
where since_launch;


-- q4: aov (gmv) night vs day since launch -> night 475.08, day 575.30
select
    time_band,
    count(*) as orders,
    round(avg(gmv), 2) as aov_gmv
from clean_delivered
where since_launch
group by time_band
order by time_band;


-- q5: on-time % (delivered <= promised) since launch -> night 80.31%, day 66.58%
select
    time_band,
    count(*) as orders,
    round(100.0 * avg(case when delivered_minutes <= promised_minutes then 1.0 else 0.0 end), 4) as on_time_pct
from clean_delivered
where since_launch
group by time_band
order by time_band;


-- q6: contribution margin per order (night vs day since launch) -> night -21.52, day +97.17
-- using generate_series so zero-order store-nights still get charged rs 2,300
with store_cost as (
    select count(*) * 2300.0 as night_fixed_cost
    from stores s
    cross join generate_series(date '2026-09-28', date '2026-11-22', interval 1 day) as gs(dt)
    where s.night_enabled
),
band_totals as (
    select
        time_band,
        count(*) as orders,
        sum(var_cm) as total_var_cm
    from clean_delivered
    where since_launch
    group by time_band
)
select
    b.time_band,
    b.orders,
    round(b.total_var_cm / b.orders, 2) as var_cm_per_order,
    case when b.time_band = 'night' then sc.night_fixed_cost else 0.0 end as fixed_cost,
    round(
        (b.total_var_cm - case when b.time_band = 'night' then sc.night_fixed_cost else 0.0 end) / b.orders,
        2
    ) as cm_per_order
from band_totals b
cross join store_cost sc
order by b.time_band;


-- q7: worst city by night contribution margin/order -> hyderabad (-52.14)
with city_fixed as (
    select
        lower(city) as city,
        count(*) as store_nights,
        count(*) * 2300.0 as fixed_cost
    from stores
    cross join generate_series(date '2026-09-28', date '2026-11-22', interval 1 day) as gs(dt)
    where night_enabled
    group by lower(city)
),
city_night as (
    select city, count(*) as night_orders, sum(var_cm) as total_var_cm
    from clean_delivered
    where since_launch and time_band = 'night'
    group by city
)
select
    c.city,
    c.night_orders,
    f.store_nights,
    round(c.night_orders * 1.0 / f.store_nights, 2) as orders_per_store_night,
    round(c.total_var_cm - f.fixed_cost, 2) as total_night_cm,
    round((c.total_var_cm - f.fixed_cost) / c.night_orders, 2) as cm_per_night_order
from city_night c
join city_fixed f on c.city = f.city
order by cm_per_night_order asc;


-- q8: night repeat rate (2+ night orders among night buyers) -> 85.72%
with buyers as (
    select customer_id, count(*) as n_orders
    from clean_delivered
    where since_launch and time_band = 'night'
    group by customer_id
)
select
    count(*) as night_buyers,
    sum(case when n_orders >= 2 then 1 else 0 end) as repeat_buyers,
    round(100.0 * avg(case when n_orders >= 2 then 1.0 else 0.0 end), 4) as repeat_rate_pct
from buyers;


-- q9: refund rate (% of gross gmv) night vs day since launch -> night 2.72%, day 1.81%
with gmv_band as (
    select time_band, sum(gmv) as gross_gmv
    from clean_delivered
    where since_launch
    group by time_band
),
ref_band as (
    select time_band, sum(abs(refund_gmv)) as refunded_gmv
    from clean_refunds
    where since_launch
    group by time_band
)
select
    g.time_band,
    round(g.gross_gmv, 2) as gross_gmv,
    round(coalesce(r.refunded_gmv, 0), 2) as refunded_gmv,
    round(100.0 * coalesce(r.refunded_gmv, 0) / g.gross_gmv, 4) as refund_rate_pct
from gmv_band g
left join ref_band r on g.time_band = r.time_band
order by g.time_band;


-- q10: duplicate rows removed -> 3,702
select (select count(*) from raw_orders) - (select count(*) from orders_dedup) as duplicates_removed;


-- q11: raw rows stamped in utc -> 102,224
select count(*) as raw_utc_rows
from raw_orders
where source_system = 'legacy_pos';


-- q12: free-delivery experiment night orders/user and % lift -> +14.86%
with user_night as (
    select
        e.customer_id,
        e.experiment_group,
        count(d.order_id) as night_orders
    from experiment_assignment e
    left join clean_delivered d
        on e.customer_id = d.customer_id
       and d.since_launch
       and d.time_band = 'night'
    group by e.customer_id, e.experiment_group
),
arm_stats as (
    select
        experiment_group,
        count(*) as assigned_users,
        sum(night_orders) as total_night_orders,
        avg(night_orders) as orders_per_user
    from user_night
    group by experiment_group
)
select
    experiment_group,
    assigned_users,
    total_night_orders,
    round(orders_per_user, 6) as night_orders_per_user,
    round(
        100.0 * (orders_per_user - min(orders_per_user) over ()) / min(orders_per_user) over (),
        4
    ) as pct_lift_vs_control
from arm_stats
order by experiment_group;


-- ---------------------------------------------------------------------------
-- supporting deep-dives (unit economics & experiment decay)
-- ---------------------------------------------------------------------------

-- hour-band contribution margin since launch
with night_fixed as (
    select count(*) * 2300.0 as cost
    from stores
    cross join generate_series(date '2026-09-28', date '2026-11-22', interval 1 day) as gs(dt)
    where night_enabled
)
select
    d.hour_band,
    count(*) as orders,
    round(avg(d.gmv), 2) as aov,
    round(avg(d.net_revenue), 2) as avg_net_rev,
    round(avg(d.rider_cost_per_order), 2) as avg_rider_cost,
    round(
        (sum(d.var_cm) - case when d.hour_band = '00-04 night' then max(nf.cost) else 0.0 end) / count(*),
        2
    ) as cm_per_order
from clean_delivered d
cross join night_fixed nf
where d.since_launch
group by d.hour_band
order by d.hour_band;


-- break-even store-night volume under paid delivery vs free delivery
select
    experiment_group,
    count(*) as night_orders,
    round(avg(gmv), 2) as avg_gmv,
    round(avg(delivery_fee), 2) as avg_fee,
    round(avg(var_cm), 2) as var_cm_per_order,
    round(2300.0 / avg(var_cm), 2) as breakeven_orders_per_store_night
from clean_delivered
where since_launch and time_band = 'night'
group by experiment_group
order by experiment_group;


-- weekly novelty decay (w9 -> w16 lift fades from +36.6% to -0.03%)
with arm_n as (
    select experiment_group, count(*) as users
    from experiment_assignment
    group by experiment_group
),
wk_orders as (
    select week_num, experiment_group, count(*) as orders
    from clean_delivered
    where since_launch and time_band = 'night'
    group by week_num, experiment_group
),
rates as (
    select
        w.week_num,
        max(case when w.experiment_group = 'free_delivery' then w.orders * 1.0 / a.users end) as treat_rate,
        max(case when w.experiment_group = 'control' then w.orders * 1.0 / a.users end) as ctrl_rate
    from wk_orders w
    join arm_n a on w.experiment_group = a.experiment_group
    group by w.week_num
)
select
    week_num,
    round(treat_rate, 6) as free_delivery_rate,
    round(ctrl_rate, 6) as control_rate,
    round(100.0 * (treat_rate - ctrl_rate) / ctrl_rate, 2) as pct_lift
from rates
order by week_num;


-- experiment per-user conversion & variable margin impact
with user_metrics as (
    select
        e.customer_id,
        e.experiment_group,
        count(case when d.since_launch and d.time_band = 'night' then 1 end) as night_orders,
        coalesce(sum(case when d.since_launch and d.time_band = 'night' then d.var_cm end), 0.0) as night_var_cm,
        coalesce(sum(case when d.since_launch then d.var_cm end), 0.0) as total_post_var_cm
    from experiment_assignment e
    left join clean_delivered d on e.customer_id = d.customer_id
    group by e.customer_id, e.experiment_group
)
select
    experiment_group,
    count(*) as assigned_users,
    round(100.0 * avg(case when night_orders > 0 then 1.0 else 0.0 end), 2) as night_conv_pct,
    round(avg(night_orders), 4) as night_orders_per_user,
    round(avg(night_var_cm), 2) as night_var_cm_per_user,
    round(avg(total_post_var_cm), 2) as total_post_var_cm_per_user
from user_metrics
group by experiment_group
order by experiment_group;
