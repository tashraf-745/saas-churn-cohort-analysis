# SaaS Churn Analysis and Cohort Reporting

An end to end analytics engineering project built in PostgreSQL for a fictional
analytics and BI SaaS company called Metricly. It takes raw subscription,
usage, and billing data through a layered pipeline and produces four analyses
that matter to any subscription business: cohort retention, an onboarding A/B
test, monthly revenue movement, and a predictive churn model.

## A note on the data

The data is synthetic. It is produced by a Python generator that simulates a
believable subscription business, including a hidden account
"health" that drives both product usage and churn risk so that falling
engagement leads to churn the way it does in a real product. The value on
display here is the data modelling, the SQL, and the analysis methodology, not
the origin of the rows. Everything is reproducible from a fixed random seed.

## What this project demonstrates

- **Cohort analysis.** Signup-month cohorts tracked across their whole life to
  show how retention decays over time.
- **Window functions.** Per-account MRR change detection, running lifetime
  value, tenure indexing, and month-over-month usage trends.
- **A/B testing.** A guided-onboarding experiment measured with proper
  eligibility handling and a two-proportion significance test.
- **Predictive churn.** A logistic regression that forecasts 90-day churn from
  engagement and account features, trained on a multi-snapshot panel.
- **Data quality.** A checks framework that validates uniqueness, completeness,
  referential integrity, value ranges, and business rules.

## The business: Metricly

Metricly sells an analytics platform to companies on monthly subscriptions
across four plan tiers (Starter, Pro, Business, Enterprise). Customers buy
seats, use the product day to day, sometimes upgrade or downgrade, and some
churn. The dataset covers 1,500 accounts that signed up between January 2023
and December 2024, observed through December 2025. About half churn over their
lifetime.

## Pipeline architecture

The pipeline uses five PostgreSQL schemas, each with one job:

```
raw      -> CSVs loaded exactly as delivered, every column text
staging  -> typed and cleaned (real dates and numbers, trimmed text, NULLIF)
core     -> conformed model: dim_accounts, fact_subscriptions, fact_usage_monthly
marts    -> analysis outputs: cohort_retention, ab_onboarding_results, churn_features
checks   -> data quality results
```

Loading everything as text in `raw` keeps ingestion bulletproof. All type
casting and cleaning happens in one place, the `staging` layer. The `core`
layer computes the truth about each customer once (churn status, tenure, MRR
movement) so the marts stay simple.

## Key findings

### Cohort retention
Retention decays steadily and most loss happens after the first year. Across
all accounts, roughly 95 percent are still active at month 3, 86 percent at
month 6, 70 percent at month 12, and 23 percent at month 24. The
`marts.cohort_retention` table holds the full signup-month by months-since-signup
grid, ready for a retention heatmap.

### Onboarding A/B test
Accounts were randomly assigned to a guided onboarding experience or a control.
Guided onboarding lifted 90-day retention from 93.1 percent to 96.0 percent, a
2.9 point absolute gain. Put another way, it cut early churn from 6.9 percent to
4.0 percent, about a 42 percent relative reduction. The two-proportion z-test
gives z = 2.47, significant at the 95 percent level.

### Churn prediction
A logistic regression trained on a monthly panel of about 18,800 account-month
snapshots predicts whether an account churns in the next 90 days.

- Cross-validated ROC AUC of about 0.80.
- Recall near 0.79, so it catches roughly four of every five churners.
- The top decile of predicted risk has a churn rate around 3.4 times the base
  rate, and the top three deciles capture about 73 percent of all churn.
- The strongest drivers are low and declining usage-per-seat, SMB segment, and
  Paid Search acquisition. Enterprise and Partner-sourced accounts are stickier.

## Repository structure

```
data/                  generated CSVs (input to the raw layer)
scripts/
  generate_data.py     synthetic data generator (standard library only)
  train_churn_model.py churn model (standard library only, pure-Python logistic regression)
sql/
  01_raw_load.sql      load CSVs into the raw schema
  02_staging.sql       typed and cleaned staging tables
  03_core.sql          dimension and fact tables, with window functions
  04_marts.sql         cohort, A/B, and churn feature marts
  05_checks.sql        data quality checks
docs/
  data_dictionary.md   table and column reference
```

## How to run

Prerequisites: PostgreSQL and Python 3. No Python packages are needed, both
scripts use the standard library only.

1. Generate the data:
   ```
   python3 scripts/generate_data.py
   ```
2. Create a database called `metricly` and, connected to it, create the five
   schemas (`raw`, `staging`, `core`, `marts`, `checks`).
3. Stage the CSVs where the server can read them. On macOS the server cannot
   read the Desktop, so copy the files to `/tmp` first:
   ```
   cp data/*.csv /tmp/
   ```
4. Run the SQL files in order against `metricly`: `01_raw_load.sql` through
   `05_checks.sql`.
5. Export the churn feature panel and train the model:
   ```
   -- in psql or pgAdmin, connected to metricly:
   COPY (SELECT * FROM marts.churn_features)
   TO '/tmp/churn_features.csv' WITH (FORMAT csv, HEADER true);
   ```
   ```
   python3 scripts/train_churn_model.py
   ```

## Tech stack

PostgreSQL 18 for the pipeline and analysis. Python 3 standard library for data
generation and modelling. Built and tested with pgAdmin 4.
