# Data dictionary

Reference for the tables that matter for analysis. The `raw` and `staging`
schemas mirror the source CSVs (accounts, subscriptions, usage_daily,
lifecycle_events, support_tickets, ab_onboarding). The `raw` versions are all
text. The `staging` versions are typed and cleaned. The tables below are the
conformed `core` model and the `marts` outputs that the analysis is built on.

## core.dim_accounts
One row per account, the customer dimension.

| Column | Type | Description |
|---|---|---|
| account_id | int | Unique account identifier |
| company_name | text | Fictional company name |
| industry | text | Account industry |
| country | text | Account country |
| segment | text | SMB, Mid-Market, or Enterprise |
| acquisition_channel | text | How the account was acquired |
| initial_plan | text | Plan tier at signup |
| signup_date | date | Date the account signed up |
| signup_month | date | Signup month, first of month, used for cohorts |
| experiment_group | text | control or treatment for the onboarding A/B test |
| is_churned | boolean | Whether the account has churned |
| churn_date | date | Date of churn, null if still active |
| churn_month | date | Churn month, first of month, null if still active |
| first_active_month | date | First month with a subscription |
| last_active_month | date | Last month with a subscription |
| tenure_months | int | Count of active subscription months |

## core.fact_subscriptions
One row per account per active month. Window-function columns describe each row
relative to the account's own timeline.

| Column | Type | Description |
|---|---|---|
| account_id | int | Account identifier |
| period_month | date | The subscription month, first of month |
| plan_tier | text | Plan tier that month |
| seats | int | Seats that month |
| mrr_amount | numeric | Monthly recurring revenue that month |
| months_since_signup | int | Month index, 0 in the signup month |
| prev_mrr | numeric | Prior month MRR, from LAG |
| mrr_change | numeric | mrr_amount minus prev_mrr |
| mrr_change_type | text | new, expansion, contraction, or flat |
| running_ltv | numeric | Cumulative MRR to date, a running total |

## core.fact_usage_monthly
One row per account per month, daily usage rolled up.

| Column | Type | Description |
|---|---|---|
| account_id | int | Account identifier |
| usage_month | date | Usage month, first of month |
| active_days | int | Days that month with at least one active user |
| avg_active_users | numeric | Average daily active users that month |
| total_queries | int | Total queries run that month |
| total_dashboards | int | Total dashboards created that month |
| total_reports | int | Total reports shared that month |
| last_active_date | date | Last day that month with activity |

## marts.cohort_retention
One row per signup-month cohort per months-since-signup value.

| Column | Type | Description |
|---|---|---|
| cohort_month | date | Signup month that defines the cohort |
| months_since_signup | int | Months elapsed since signup |
| cohort_size | int | Accounts in the cohort |
| accounts_retained | int | Accounts still active at this point |
| retention_rate | numeric | accounts_retained divided by cohort_size |

## marts.ab_onboarding_results
One row per experiment group.

| Column | Type | Description |
|---|---|---|
| experiment_group | text | control or treatment |
| n_accounts | int | Eligible accounts in the group |
| retained_1m | int | Accounts retained at 1 month |
| retention_1m | numeric | 1-month retention rate |
| retained_3m | int | Accounts retained at 3 months |
| retention_3m | numeric | 90-day retention rate, the primary metric |

## marts.churn_features
The training panel for the churn model. One row per account per monthly
snapshot while the account is active and at least 3 months old. Every feature is
known as of the snapshot month. The label looks 90 days into the future.

| Column | Type | Description |
|---|---|---|
| account_id | int | Account identifier |
| snapshot_month | date | The month the features are measured as of |
| segment | text | Account segment |
| acquisition_channel | text | Acquisition channel |
| plan_tier | text | Plan tier at the snapshot |
| mrr_change_type | text | Revenue movement at the snapshot |
| experiment_group | text | A/B group |
| seats | int | Seats at the snapshot |
| mrr_amount | numeric | MRR at the snapshot |
| tenure_months | int | Months since signup at the snapshot |
| active_days_last_month | int | Active days in the snapshot month |
| avg_active_users | numeric | Average daily active users that month |
| queries_last_month | int | Queries run that month |
| active_days_3mo_ago | int | Active days 3 months earlier |
| avg_active_users_3mo_ago | numeric | Average daily active users 3 months earlier |
| active_days_trend | int | Active days now minus 3 months ago |
| avg_active_users_trend | numeric | Average users now minus 3 months ago |
| users_per_seat | numeric | Average active users divided by seats |
| users_per_seat_3mo | numeric | Same, 3 months earlier |
| users_per_seat_trend | numeric | Change in users per seat over 3 months |
| tickets_90d | int | Support tickets in the 90 days up to the snapshot |
| unresolved_tickets_90d | int | Unresolved tickets in that window |
| churned_next_90d | int | Label: 1 if the account churns in the next 90 days |

## checks.results
One row per data quality check run.

| Column | Type | Description |
|---|---|---|
| check_name | text | Name of the check |
| category | text | uniqueness, completeness, referential integrity, validity, or business logic |
| violations | bigint | Number of rows that violate the check |
| status | text | PASS, WARN, or FAIL |
| checked_at | timestamptz | When the check ran |
