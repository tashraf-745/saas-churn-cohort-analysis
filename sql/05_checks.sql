-- ============================================================================
-- 05_checks.sql
-- Data quality framework. Runs a battery of checks across the pipeline and
-- records each result in checks.results with a PASS / WARN / FAIL status.
-- A check "passes" when it finds zero violating rows. Run connected to metricly.
-- ============================================================================

DROP TABLE IF EXISTS checks.results;
CREATE TABLE checks.results (
    check_name  text,
    category    text,
    violations  bigint,
    status      text,
    checked_at  timestamptz DEFAULT now()
);

INSERT INTO checks.results (check_name, category, violations, status)
SELECT check_name, category, violations,
       CASE
           WHEN violations = 0            THEN 'PASS'
           WHEN check_name LIKE 'WARN:%'  THEN 'WARN'
           ELSE 'FAIL'
       END AS status
FROM (
    -- uniqueness -----------------------------------------------------------
    SELECT 'dim_accounts: one row per account' AS check_name,
           'uniqueness' AS category,
           COUNT(*) - COUNT(DISTINCT account_id) AS violations
    FROM core.dim_accounts
    UNION ALL
    SELECT 'fact_subscriptions: one row per account-month', 'uniqueness',
           COUNT(*) - COUNT(DISTINCT (account_id, period_month))
    FROM core.fact_subscriptions
    UNION ALL
    SELECT 'churn_features: one row per account-snapshot', 'uniqueness',
           COUNT(*) - COUNT(DISTINCT (account_id, snapshot_month))
    FROM marts.churn_features

    -- completeness ---------------------------------------------------------
    UNION ALL
    SELECT 'dim_accounts: account_id is never null', 'completeness',
           COUNT(*) FILTER (WHERE account_id IS NULL)
    FROM core.dim_accounts
    UNION ALL
    SELECT 'fact_subscriptions: mrr_amount is never null', 'completeness',
           COUNT(*) FILTER (WHERE mrr_amount IS NULL)
    FROM core.fact_subscriptions
    UNION ALL
    SELECT 'dim_accounts: signup_date is never null', 'completeness',
           COUNT(*) FILTER (WHERE signup_date IS NULL)
    FROM core.dim_accounts

    -- referential integrity ------------------------------------------------
    UNION ALL
    SELECT 'fact_subscriptions: every account exists in dim_accounts',
           'referential integrity',
           COUNT(*) FILTER (WHERE d.account_id IS NULL)
    FROM core.fact_subscriptions f
    LEFT JOIN core.dim_accounts d ON d.account_id = f.account_id
    UNION ALL
    SELECT 'fact_usage_monthly: every account exists in dim_accounts',
           'referential integrity',
           COUNT(*) FILTER (WHERE d.account_id IS NULL)
    FROM core.fact_usage_monthly u
    LEFT JOIN core.dim_accounts d ON d.account_id = u.account_id

    -- validity -------------------------------------------------------------
    UNION ALL
    SELECT 'fact_subscriptions: mrr_amount is non-negative', 'validity',
           COUNT(*) FILTER (WHERE mrr_amount < 0)
    FROM core.fact_subscriptions
    UNION ALL
    SELECT 'fact_subscriptions: seats is positive', 'validity',
           COUNT(*) FILTER (WHERE seats <= 0)
    FROM core.fact_subscriptions
    UNION ALL
    SELECT 'cohort_retention: rate is between 0 and 1', 'validity',
           COUNT(*) FILTER (WHERE retention_rate < 0 OR retention_rate > 1)
    FROM marts.cohort_retention
    UNION ALL
    SELECT 'churn_features: label is 0 or 1', 'validity',
           COUNT(*) FILTER (WHERE churned_next_90d NOT IN (0, 1))
    FROM marts.churn_features

    -- business logic -------------------------------------------------------
    UNION ALL
    SELECT 'dim_accounts: churn never precedes signup month', 'business logic',
           COUNT(*) FILTER (WHERE churn_month < signup_month)
    FROM core.dim_accounts
    UNION ALL
    SELECT 'dim_accounts: churned accounts have a churn_date', 'business logic',
           COUNT(*) FILTER (WHERE is_churned AND churn_date IS NULL)
    FROM core.dim_accounts
    UNION ALL
    SELECT 'dim_accounts: active accounts have no churn_date', 'business logic',
           COUNT(*) FILTER (WHERE NOT is_churned AND churn_date IS NOT NULL)
    FROM core.dim_accounts
    UNION ALL
    SELECT 'cohort_retention: month 0 retention equals 1', 'business logic',
           COUNT(*) FILTER (WHERE months_since_signup = 0 AND retention_rate <> 1)
    FROM marts.cohort_retention

    -- known, benign anomaly (instant churns leave no usage footprint) -------
    UNION ALL
    SELECT 'WARN: subscription months with no usage rows', 'business logic',
           COUNT(*) FILTER (WHERE u.account_id IS NULL)
    FROM core.fact_subscriptions f
    LEFT JOIN core.fact_usage_monthly u
           ON u.account_id = f.account_id
          AND u.usage_month = f.period_month
) q;
