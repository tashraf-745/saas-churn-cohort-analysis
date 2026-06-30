-- ============================================================================
-- 04_marts.sql
-- The analysis outputs, one mart per story: cohort retention, the onboarding
-- A/B test result, and the churn feature panel for the predictive model.
-- Run connected to the metricly database.
-- ============================================================================

-- cohort_retention: signup-month cohorts by months since signup --------------
DROP TABLE IF EXISTS marts.cohort_retention;
CREATE TABLE marts.cohort_retention AS
WITH cohort_size AS (
    SELECT signup_month AS cohort_month,
           COUNT(*)     AS cohort_size
    FROM core.dim_accounts
    GROUP BY signup_month
),
retained AS (
    SELECT d.signup_month                 AS cohort_month,
           f.months_since_signup,
           COUNT(DISTINCT f.account_id)    AS accounts_retained
    FROM core.fact_subscriptions f
    JOIN core.dim_accounts d ON d.account_id = f.account_id
    GROUP BY d.signup_month, f.months_since_signup
)
SELECT
    r.cohort_month,
    r.months_since_signup,
    cs.cohort_size,
    r.accounts_retained,
    ROUND(r.accounts_retained::numeric / cs.cohort_size, 4) AS retention_rate
FROM retained r
JOIN cohort_size cs ON cs.cohort_month = r.cohort_month
ORDER BY r.cohort_month, r.months_since_signup;

-- ab_onboarding_results: retention by experiment group -----------------------
-- Only accounts old enough to observe a 90-day outcome are eligible.
DROP TABLE IF EXISTS marts.ab_onboarding_results;
CREATE TABLE marts.ab_onboarding_results AS
WITH eligible AS (
    SELECT account_id, experiment_group, tenure_months
    FROM core.dim_accounts
    WHERE signup_month <= DATE '2025-09-01'
)
SELECT
    experiment_group,
    COUNT(*)                                  AS n_accounts,
    SUM((tenure_months >= 2)::int)            AS retained_1m,
    ROUND(AVG((tenure_months >= 2)::int), 4)  AS retention_1m,
    SUM((tenure_months >= 4)::int)            AS retained_3m,
    ROUND(AVG((tenure_months >= 4)::int), 4)  AS retention_3m
FROM eligible
GROUP BY experiment_group
ORDER BY experiment_group;

-- churn_features: the training PANEL for the churn model ----------------------
-- One row per account per monthly snapshot (2023-06 .. 2025-09) while the
-- account is active and at least 3 months old. Every feature is known as of
-- the snapshot month; the label is whether the account churns in the 3 months
-- after it. Taking many monthly snapshots (rather than one) turns a few dozen
-- churn examples into a few thousand, which is what makes the model learnable.
DROP TABLE IF EXISTS marts.churn_features;
CREATE TABLE marts.churn_features AS
WITH snapshots AS (
    SELECT generate_series(DATE '2023-06-01', DATE '2025-09-01', INTERVAL '1 month')::date
           AS snapshot_month
),
base AS (                            -- active account-months, at least 3 months old
    SELECT sn.snapshot_month,
           f.account_id,
           f.plan_tier,
           f.seats,
           f.mrr_amount,
           f.months_since_signup AS tenure_months,
           f.mrr_change_type
    FROM snapshots sn
    JOIN core.fact_subscriptions f
      ON f.period_month = sn.snapshot_month
     AND f.months_since_signup >= 3
),
tk AS (                              -- support load in the 90 days up to each snapshot
    SELECT b.account_id, b.snapshot_month,
           COUNT(*)                                        AS tickets_90d,
           COUNT(*) FILTER (WHERE t.resolved_date IS NULL) AS unresolved_90d
    FROM base b
    JOIN staging.support_tickets t
      ON t.account_id = b.account_id
     AND t.created_date >= (b.snapshot_month - INTERVAL '2 month')
     AND t.created_date <  (b.snapshot_month + INTERVAL '1 month')
    GROUP BY b.account_id, b.snapshot_month
)
SELECT
    b.account_id,
    b.snapshot_month,
    d.segment,
    d.acquisition_channel,
    b.plan_tier,
    b.mrr_change_type,
    d.experiment_group,
    b.seats,
    b.mrr_amount,
    b.tenure_months,
    COALESCE(un.active_days, 0)                                        AS active_days_last_month,
    COALESCE(un.avg_active_users, 0)                                   AS avg_active_users,
    COALESCE(un.total_queries, 0)                                      AS queries_last_month,
    COALESCE(up.active_days, 0)                                        AS active_days_3mo_ago,
    COALESCE(up.avg_active_users, 0)                                   AS avg_active_users_3mo_ago,
    COALESCE(un.active_days, 0) - COALESCE(up.active_days, 0)          AS active_days_trend,
    COALESCE(un.avg_active_users, 0) - COALESCE(up.avg_active_users, 0) AS avg_active_users_trend,
    ROUND(COALESCE(un.avg_active_users, 0) / b.seats, 3)              AS users_per_seat,
    ROUND(COALESCE(up.avg_active_users, 0) / b.seats, 3)              AS users_per_seat_3mo,
    ROUND(COALESCE(un.avg_active_users, 0) / b.seats, 3)
        - ROUND(COALESCE(up.avg_active_users, 0) / b.seats, 3)        AS users_per_seat_trend,
    COALESCE(tk.tickets_90d, 0)                                       AS tickets_90d,
    COALESCE(tk.unresolved_90d, 0)                                    AS unresolved_tickets_90d,
    CASE WHEN d.churn_date >= (b.snapshot_month + INTERVAL '1 month')
          AND d.churn_date <  (b.snapshot_month + INTERVAL '4 month')
         THEN 1 ELSE 0 END                                            AS churned_next_90d
FROM base b
JOIN core.dim_accounts d ON d.account_id = b.account_id
LEFT JOIN core.fact_usage_monthly un
       ON un.account_id = b.account_id
      AND un.usage_month = b.snapshot_month
LEFT JOIN core.fact_usage_monthly up
       ON up.account_id = b.account_id
      AND up.usage_month = (b.snapshot_month - INTERVAL '3 month')::date
LEFT JOIN tk
       ON tk.account_id = b.account_id
      AND tk.snapshot_month = b.snapshot_month;
