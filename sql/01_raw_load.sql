-- ============================================================================
-- 01_raw_load.sql
-- Loads the six generated CSVs from /tmp into the raw schema, exactly as
-- delivered, with every column as text. Run this connected to the metricly
-- database. The CSVs must already be staged in /tmp (copied there because
-- macOS blocks PostgreSQL from reading the Desktop / iCloud folders).
-- ============================================================================

-- accounts ------------------------------------------------------------------
DROP TABLE IF EXISTS raw.accounts;
CREATE TABLE raw.accounts (
    account_id           text,
    company_name         text,
    industry             text,
    country              text,
    segment              text,
    signup_date          text,
    acquisition_channel  text,
    initial_plan         text
);
COPY raw.accounts FROM '/tmp/accounts.csv' WITH (FORMAT csv, HEADER true);

-- subscriptions -------------------------------------------------------------
DROP TABLE IF EXISTS raw.subscriptions;
CREATE TABLE raw.subscriptions (
    account_id    text,
    period_month  text,
    plan_tier     text,
    seats         text,
    mrr_amount    text,
    status        text
);
COPY raw.subscriptions FROM '/tmp/subscriptions.csv' WITH (FORMAT csv, HEADER true);

-- usage_daily ---------------------------------------------------------------
DROP TABLE IF EXISTS raw.usage_daily;
CREATE TABLE raw.usage_daily (
    account_id          text,
    usage_date          text,
    active_users        text,
    dashboards_created  text,
    queries_run         text,
    reports_shared      text
);
COPY raw.usage_daily FROM '/tmp/usage_daily.csv' WITH (FORMAT csv, HEADER true);

-- lifecycle_events ----------------------------------------------------------
DROP TABLE IF EXISTS raw.lifecycle_events;
CREATE TABLE raw.lifecycle_events (
    event_id    text,
    account_id  text,
    event_date  text,
    event_type  text,
    from_plan   text,
    to_plan     text
);
COPY raw.lifecycle_events FROM '/tmp/lifecycle_events.csv' WITH (FORMAT csv, HEADER true);

-- support_tickets -----------------------------------------------------------
DROP TABLE IF EXISTS raw.support_tickets;
CREATE TABLE raw.support_tickets (
    ticket_id      text,
    account_id     text,
    created_date   text,
    priority       text,
    resolved_date  text
);
COPY raw.support_tickets FROM '/tmp/support_tickets.csv' WITH (FORMAT csv, HEADER true);

-- ab_onboarding -------------------------------------------------------------
DROP TABLE IF EXISTS raw.ab_onboarding;
CREATE TABLE raw.ab_onboarding (
    account_id        text,
    experiment_group  text,
    enrolled_date     text
);
COPY raw.ab_onboarding FROM '/tmp/ab_onboarding.csv' WITH (FORMAT csv, HEADER true);
