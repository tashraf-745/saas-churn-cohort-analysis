-- ============================================================================
-- 03_core.sql
-- The conformed, analysis-ready model. One customer dimension and two monthly
-- facts. Window functions on the subscription fact compute tenure, MRR change,
-- and running lifetime value. Run connected to the metricly database.
-- ============================================================================

-- dim_accounts: one row per account, enriched with churn status and tenure ---
DROP TABLE IF EXISTS core.dim_accounts;
CREATE TABLE core.dim_accounts AS
WITH churn AS (
    SELECT account_id, event_date AS churn_date
    FROM staging.lifecycle_events
    WHERE event_type = 'churn'
),
sub_span AS (
    SELECT account_id,
           MIN(period_month) AS first_active_month,
           MAX(period_month) AS last_active_month,
           COUNT(*)          AS tenure_months
    FROM staging.subscriptions
    GROUP BY account_id
)
SELECT
    a.account_id,
    a.company_name,
    a.industry,
    a.country,
    a.segment,
    a.acquisition_channel,
    a.initial_plan,
    a.signup_date,
    date_trunc('month', a.signup_date)::date  AS signup_month,
    ab.experiment_group,
    (c.account_id IS NOT NULL)                AS is_churned,
    c.churn_date,
    date_trunc('month', c.churn_date)::date   AS churn_month,
    s.first_active_month,
    s.last_active_month,
    s.tenure_months
FROM staging.accounts a
LEFT JOIN staging.ab_onboarding ab ON ab.account_id = a.account_id
LEFT JOIN churn c                  ON c.account_id  = a.account_id
LEFT JOIN sub_span s               ON s.account_id  = a.account_id;

-- fact_subscriptions: monthly MRR with window-function columns ---------------
DROP TABLE IF EXISTS core.fact_subscriptions;
CREATE TABLE core.fact_subscriptions AS
SELECT
    s.account_id,
    s.period_month,
    s.plan_tier,
    s.seats,
    s.mrr_amount,
    ( (EXTRACT(YEAR  FROM s.period_month) - EXTRACT(YEAR  FROM d.signup_month)) * 12
    + (EXTRACT(MONTH FROM s.period_month) - EXTRACT(MONTH FROM d.signup_month))
    )::int                                  AS months_since_signup,
    LAG(s.mrr_amount) OVER w                AS prev_mrr,
    s.mrr_amount - LAG(s.mrr_amount) OVER w AS mrr_change,
    CASE
        WHEN LAG(s.mrr_amount) OVER w IS NULL          THEN 'new'
        WHEN s.mrr_amount > LAG(s.mrr_amount) OVER w   THEN 'expansion'
        WHEN s.mrr_amount < LAG(s.mrr_amount) OVER w   THEN 'contraction'
        ELSE 'flat'
    END                                     AS mrr_change_type,
    SUM(s.mrr_amount) OVER w                AS running_ltv
FROM staging.subscriptions s
JOIN core.dim_accounts d ON d.account_id = s.account_id
WINDOW w AS (PARTITION BY s.account_id ORDER BY s.period_month);

-- fact_usage_monthly: daily usage rolled up to one row per account-month -----
DROP TABLE IF EXISTS core.fact_usage_monthly;
CREATE TABLE core.fact_usage_monthly AS
SELECT
    account_id,
    date_trunc('month', usage_date)::date            AS usage_month,
    COUNT(*) FILTER (WHERE active_users > 0)          AS active_days,
    ROUND(AVG(active_users), 1)                       AS avg_active_users,
    SUM(queries_run)                                  AS total_queries,
    SUM(dashboards_created)                           AS total_dashboards,
    SUM(reports_shared)                               AS total_reports,
    MAX(usage_date) FILTER (WHERE active_users > 0)   AS last_active_date
FROM staging.usage_daily
GROUP BY account_id, date_trunc('month', usage_date);
