"""
Metricly synthetic data generator
==================================

Metricly is a fictional analytics / BI SaaS (think Looker or Mode). This script
manufactures a realistic subscription business so the SQL project can demonstrate
cohort analysis, window functions, predictive churn, and A/B testing.

The data is SYNTHETIC. Nothing here is real. The point of generating it instead
of downloading it is control: the churn drivers, cohort decay, and the onboarding
experiment effect are all deliberately built in so the later SQL has real signal
to find.

Causal model of churn
---------------------
Each account carries a hidden "health" between 0 and 1 that drifts month to month.
Health does two things at once, which is what makes churn predictable:
  1. It scales usage. A fading account logs in less, runs fewer queries, and
     shares fewer reports for months before it leaves.
  2. It drives churn risk. Low health raises the monthly cancellation hazard.
So declining engagement LEADS churn, exactly as it does in a real product, and a
model can learn that pattern from the usage features.

Run it with:
    python3 scripts/generate_data.py

It writes six CSV files into the data/ folder. It uses only the Python standard
library and a fixed random seed, so the output is identical every time.
"""

import csv
import os
import random
from datetime import date, timedelta

# ----------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------
SEED = 42
N_ACCOUNTS = 1500
SIGNUP_START = date(2023, 1, 1)
SIGNUP_END = date(2024, 12, 31)
OBSERVATION_END = date(2025, 12, 31)   # the day the data set was "snapshotted"

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

random.seed(SEED)

# ----------------------------------------------------------------------------
# Reference lists and pricing
# ----------------------------------------------------------------------------
PRICE_PER_SEAT = {"Starter": 25, "Pro": 45, "Business": 75, "Enterprise": 120}
PLAN_ORDER = ["Starter", "Pro", "Business", "Enterprise"]

SEGMENTS = ["SMB", "Mid-Market", "Enterprise"]
SEGMENT_WEIGHTS = [0.55, 0.30, 0.15]

# plan choices and seat ranges per segment
SEGMENT_PLANS = {
    "SMB": (["Starter", "Pro"], [0.6, 0.4], (3, 20)),
    "Mid-Market": (["Pro", "Business"], [0.5, 0.5], (15, 75)),
    "Enterprise": (["Business", "Enterprise"], [0.45, 0.55], (60, 400)),
}

CHANNELS = ["Organic", "Paid Search", "Referral", "Outbound", "Partner"]
CHANNEL_WEIGHTS = [0.30, 0.25, 0.20, 0.15, 0.10]

INDUSTRIES = ["Software", "Finance", "Healthcare", "Retail", "Education",
              "Manufacturing", "Media", "Logistics", "Real Estate", "Energy"]

COUNTRIES = ["United States", "United Kingdom", "Canada", "Germany", "Australia",
             "France", "Netherlands", "India", "Singapore", "Brazil"]
COUNTRY_WEIGHTS = [0.40, 0.12, 0.08, 0.07, 0.06, 0.06, 0.05, 0.06, 0.05, 0.05]

# building blocks for fake company names
NAME_PREFIX = ["North", "Blue", "Bright", "Swift", "Iron", "Apex", "Cedar", "Vertex",
               "Lumen", "Quantum", "Summit", "Atlas", "Nova", "Pioneer", "Stellar",
               "Cobalt", "Granite", "Harbor", "Orbit", "Pine"]
NAME_CORE = ["Data", "Cloud", "Metrics", "Logic", "Signal", "Pulse", "Insight", "Grid",
             "Stack", "Works", "Labs", "Systems", "Analytics", "Digital", "Ventures",
             "Health", "Retail", "Capital", "Media", "Logistics"]
NAME_SUFFIX = ["Inc", "LLC", "Group", "Co", "Holdings", "Partners", "Technologies"]

# churn hazard building blocks (combined multiplicatively with health, see below)
SEGMENT_HAZARD = {"SMB": 0.038, "Mid-Market": 0.022, "Enterprise": 0.012}
PLAN_MULT = {"Starter": 1.30, "Pro": 1.05, "Business": 0.90, "Enterprise": 0.80}
CHANNEL_MULT = {"Organic": 1.00, "Paid Search": 1.30, "Referral": 0.80,
                "Outbound": 1.15, "Partner": 0.75}


# ----------------------------------------------------------------------------
# Date helpers
# ----------------------------------------------------------------------------
def month_floor(d):
    return date(d.year, d.month, 1)


def add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, 1)


def last_day_of_month(d):
    return add_months(month_floor(d), 1) - timedelta(days=1)


def random_day_in_month(d):
    last = last_day_of_month(d).day
    return date(d.year, d.month, random.randint(1, last))


def daterange(start, end):
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def company_name():
    return f"{random.choice(NAME_PREFIX)}{random.choice(NAME_CORE)} {random.choice(NAME_SUFFIX)}"


def weighted_choice(options, weights):
    return random.choices(options, weights=weights, k=1)[0]


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


# ----------------------------------------------------------------------------
# Main generation
# ----------------------------------------------------------------------------
def main():
    accounts = []
    subscriptions = []
    usage = []
    lifecycle = []
    tickets = []
    ab = []

    event_id = 1
    ticket_id = 1
    obs_month = month_floor(OBSERVATION_END)

    for account_id in range(1001, 1001 + N_ACCOUNTS):
        # ---- static account attributes ----
        segment = weighted_choice(SEGMENTS, SEGMENT_WEIGHTS)
        plan_options, plan_weights, seat_range = SEGMENT_PLANS[segment]
        plan = weighted_choice(plan_options, plan_weights)
        seats = random.randint(*seat_range)
        channel = weighted_choice(CHANNELS, CHANNEL_WEIGHTS)
        industry = random.choice(INDUSTRIES)
        country = weighted_choice(COUNTRIES, COUNTRY_WEIGHTS)
        signup = SIGNUP_START + timedelta(
            days=random.randint(0, (SIGNUP_END - SIGNUP_START).days))
        group = random.choice(["control", "treatment"])

        quality = random.uniform(0.9, 1.1)        # small latent churn-proneness
        intensity = random.uniform(0.40, 0.58)    # per-account usage intensity per seat
        health = random.uniform(0.60, 0.95)       # starting engagement health
        if random.random() < 0.40:                # an at-risk account: engagement fades
            drift = random.uniform(-0.085, -0.030)
        else:                                     # a healthy account: roughly stable
            drift = random.uniform(-0.015, 0.010)

        accounts.append({
            "account_id": account_id,
            "company_name": company_name(),
            "industry": industry,
            "country": country,
            "segment": segment,
            "signup_date": signup.isoformat(),
            "acquisition_channel": channel,
            "initial_plan": plan,
        })
        ab.append({
            "account_id": account_id,
            "experiment_group": group,
            "enrolled_date": signup.isoformat(),
        })
        lifecycle.append({
            "event_id": event_id, "account_id": account_id,
            "event_date": signup.isoformat(), "event_type": "signup",
            "from_plan": "", "to_plan": plan,
        })
        event_id += 1

        # ---- walk the account month by month ----
        months_data = []     # one entry per active month
        churned = False
        churn_date = None
        months_since_downgrade = 99
        cur_month = month_floor(signup)
        tenure = 0

        while cur_month <= obs_month:
            # plan changes (never in the very first month)
            if tenure > 0:
                r = random.random()
                if r < 0.020 and PLAN_ORDER.index(plan) < 3:      # upgrade tier
                    new_plan = PLAN_ORDER[PLAN_ORDER.index(plan) + 1]
                    lifecycle.append({
                        "event_id": event_id, "account_id": account_id,
                        "event_date": random_day_in_month(cur_month).isoformat(),
                        "event_type": "upgrade", "from_plan": plan, "to_plan": new_plan})
                    event_id += 1
                    plan = new_plan
                    seats = int(seats * random.uniform(1.05, 1.30))
                    health = clamp(health + 0.05, 0.02, 1.0)      # upgrades reflect happy customers
                elif r < 0.045:                                   # add seats only
                    seats = int(seats * random.uniform(1.05, 1.25))
                elif r < 0.060 and PLAN_ORDER.index(plan) > 0:    # downgrade tier
                    new_plan = PLAN_ORDER[PLAN_ORDER.index(plan) - 1]
                    lifecycle.append({
                        "event_id": event_id, "account_id": account_id,
                        "event_date": random_day_in_month(cur_month).isoformat(),
                        "event_type": "downgrade", "from_plan": plan, "to_plan": new_plan})
                    event_id += 1
                    plan = new_plan
                    seats = max(2, int(seats * random.uniform(0.70, 0.95)))
                    months_since_downgrade = 0
                    health = clamp(health - 0.10, 0.02, 1.0)      # downgrades signal trouble

            # evolve health for this month
            health = clamp(health + drift + random.gauss(0, 0.015), 0.02, 1.0)

            mrr = seats * PRICE_PER_SEAT[plan]
            months_data.append({"month": cur_month, "plan": plan,
                                "seats": seats, "mrr": mrr, "health": health})

            # churn hazard: low health raises risk, on top of segment/plan/channel
            health_factor = clamp((1.0 - health) ** 2 * 5.5 + 0.04, 0.04, 5.0)
            h = (SEGMENT_HAZARD[segment] * PLAN_MULT[plan] * CHANNEL_MULT[channel]
                 * quality * health_factor)
            if tenure < 3:
                h *= 1.30                       # early-life onboarding risk
                if group == "treatment":
                    h *= 0.60                   # the A/B onboarding effect
            if months_since_downgrade <= 2:
                h *= 1.40
            h = clamp(h, 0.002, 0.60)

            if random.random() < h:
                churned = True
                churn_date = random_day_in_month(cur_month)
                lifecycle.append({
                    "event_id": event_id, "account_id": account_id,
                    "event_date": churn_date.isoformat(), "event_type": "churn",
                    "from_plan": plan, "to_plan": ""})
                event_id += 1
                break

            months_since_downgrade += 1
            cur_month = add_months(cur_month, 1)
            tenure += 1

        # ---- emit subscription rows and daily usage ----
        n_months = len(months_data)
        for i, md in enumerate(months_data):
            m = md["month"]
            health_m = md["health"]
            subscriptions.append({
                "account_id": account_id,
                "period_month": m.isoformat(),
                "plan_tier": md["plan"],
                "seats": md["seats"],
                "mrr_amount": md["mrr"],
                "status": "active",
            })

            day_start = max(month_floor(m), signup)
            day_end = last_day_of_month(m)
            if churned and i == n_months - 1:
                day_end = churn_date
            day_end = min(day_end, OBSERVATION_END)

            # usage scales with seats, the account's intensity, and current health
            base_active = md["seats"] * intensity * health_m
            for day in daterange(day_start, day_end):
                wk = 0.5 if day.weekday() >= 5 else 1.0    # weekends are quieter
                active_users = max(0, int(random.gauss(base_active * wk,
                                                        base_active * 0.25 + 0.5)))
                dashboards = max(0, int(random.gauss(active_users * 0.15, 1.2)))
                queries = max(0, int(random.gauss(active_users * 3.5, active_users * 0.8 + 1)))
                reports = max(0, int(random.gauss(active_users * 0.08, 0.8)))
                usage.append({
                    "account_id": account_id,
                    "usage_date": day.isoformat(),
                    "active_users": active_users,
                    "dashboards_created": dashboards,
                    "queries_run": queries,
                    "reports_shared": reports,
                })

            # support tickets: struggling (low health) accounts raise more
            ticket_prob = 0.10 + (1.0 - health_m) * 0.22
            if random.random() < ticket_prob:
                created = random_day_in_month(m)
                if created < signup:
                    created = signup
                priority = weighted_choice(
                    ["Low", "Medium", "High", "Urgent"],
                    [0.40, 0.35, 0.18, 0.07])
                resolved_prob = clamp(0.85 - (1.0 - health_m) * 0.40, 0.30, 0.90)
                if random.random() < resolved_prob:
                    resolved = (created + timedelta(days=random.randint(0, 9))).isoformat()
                else:
                    resolved = ""
                tickets.append({
                    "ticket_id": ticket_id, "account_id": account_id,
                    "created_date": created.isoformat(), "priority": priority,
                    "resolved_date": resolved})
                ticket_id += 1

    # ---- write CSV files ----
    write_csv("accounts.csv", accounts,
              ["account_id", "company_name", "industry", "country", "segment",
               "signup_date", "acquisition_channel", "initial_plan"])
    write_csv("subscriptions.csv", subscriptions,
              ["account_id", "period_month", "plan_tier", "seats", "mrr_amount", "status"])
    write_csv("usage_daily.csv", usage,
              ["account_id", "usage_date", "active_users", "dashboards_created",
               "queries_run", "reports_shared"])
    write_csv("lifecycle_events.csv", lifecycle,
              ["event_id", "account_id", "event_date", "event_type",
               "from_plan", "to_plan"])
    write_csv("support_tickets.csv", tickets,
              ["ticket_id", "account_id", "created_date", "priority", "resolved_date"])
    write_csv("ab_onboarding.csv", ab,
              ["account_id", "experiment_group", "enrolled_date"])

    # ---- short summary to the console ----
    churn_count = sum(1 for e in lifecycle if e["event_type"] == "churn")
    print("Metricly data generated in:", DATA_DIR)
    print(f"  accounts.csv          {len(accounts):>8,} rows")
    print(f"  subscriptions.csv     {len(subscriptions):>8,} rows")
    print(f"  usage_daily.csv       {len(usage):>8,} rows")
    print(f"  lifecycle_events.csv  {len(lifecycle):>8,} rows")
    print(f"  support_tickets.csv   {len(tickets):>8,} rows")
    print(f"  ab_onboarding.csv     {len(ab):>8,} rows")
    print(f"  churned accounts:     {churn_count:>8,} of {len(accounts):,}"
          f"  ({churn_count / len(accounts) * 100:.1f}%)")


def write_csv(filename, rows, fieldnames):
    path = os.path.join(DATA_DIR, filename)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
