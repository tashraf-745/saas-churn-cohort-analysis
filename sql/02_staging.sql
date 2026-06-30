-- ============================================================================
-- 02_staging.sql
-- Typed and lightly cleaned versions of the raw tables. Text becomes real
-- dates and numbers, whitespace is trimmed, and intentional blanks become
-- proper NULLs via NULLIF. Run connected to the metricly database.
-- ============================================================================

DROP TABLE IF EXISTS staging.accounts;
CREATE TABLE staging.accounts AS
SELECT
    account_id::int             AS account_id,
    btrim(company_name)         AS company_name,
    btrim(industry)             AS industry,
    btrim(country)              AS country,
    btrim(segment)              AS segment,
    signup_date::date           AS signup_date,
    btrim(acquisition_channel)  AS acquisition_channel,
    btrim(initial_plan)         AS initial_plan
FROM raw.accounts;

DROP TABLE IF EXISTS staging.subscriptions;
CREATE TABLE staging.subscriptions AS
SELECT
    account_id::int      AS account_id,
    period_month::date   AS period_month,
    btrim(plan_tier)     AS plan_tier,
    seats::int           AS seats,
    mrr_amount::numeric  AS mrr_amount,
    btrim(status)        AS status
FROM raw.subscriptions;

DROP TABLE IF EXISTS staging.usage_daily;
CREATE TABLE staging.usage_daily AS
SELECT
    account_id::int          AS account_id,
    usage_date::date         AS usage_date,
    active_users::int        AS active_users,
    dashboards_created::int  AS dashboards_created,
    queries_run::int         AS queries_run,
    reports_shared::int      AS reports_shared
FROM raw.usage_daily;

DROP TABLE IF EXISTS staging.lifecycle_events;
CREATE TABLE staging.lifecycle_events AS
SELECT
    event_id::int                 AS event_id,
    account_id::int               AS account_id,
    event_date::date              AS event_date,
    btrim(event_type)             AS event_type,
    NULLIF(btrim(from_plan), '')  AS from_plan,
    NULLIF(btrim(to_plan), '')    AS to_plan
FROM raw.lifecycle_events;

DROP TABLE IF EXISTS staging.support_tickets;
CREATE TABLE staging.support_tickets AS
SELECT
    ticket_id::int                          AS ticket_id,
    account_id::int                         AS account_id,
    created_date::date                      AS created_date,
    btrim(priority)                         AS priority,
    NULLIF(btrim(resolved_date), '')::date  AS resolved_date
FROM raw.support_tickets;

DROP TABLE IF EXISTS staging.ab_onboarding;
CREATE TABLE staging.ab_onboarding AS
SELECT
    account_id::int          AS account_id,
    btrim(experiment_group)  AS experiment_group,
    enrolled_date::date      AS enrolled_date
FROM raw.ab_onboarding;
