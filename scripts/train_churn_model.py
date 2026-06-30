"""
Metricly churn model
====================

Reads the churn feature table exported from PostgreSQL and trains a logistic
regression to predict whether an account churns in the 90 days after the
2025-06-30 snapshot.

The SQL did the analyst work (a clean, leak-free feature table). This script
does the modelling, implemented in pure standard-library Python so there is
nothing to install. It handles the class imbalance with positive-class
weighting and reports the metrics that actually matter for a rare event:
ROC AUC (cross-validated), plus precision and recall on a held-out test set.

Export the feature table first (run this in pgAdmin, connected to metricly):
    COPY (SELECT * FROM marts.churn_features)
    TO '/tmp/churn_features.csv' WITH (FORMAT csv, HEADER true);

Then run:
    python3 scripts/train_churn_model.py
"""

import csv
import math
import random
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "/tmp/churn_features.csv"
SEED = 42
random.seed(SEED)

NUMERIC = [
    "seats", "mrr_amount", "tenure_months",
    "active_days_last_month", "avg_active_users", "queries_last_month",
    "active_days_3mo_ago", "avg_active_users_3mo_ago",
    "active_days_trend", "avg_active_users_trend",
    "tickets_90d", "unresolved_tickets_90d",
]
CATEGORICAL = ["segment", "acquisition_channel", "plan_tier",
               "mrr_change_type", "experiment_group"]
TARGET = "churned_next_90d"


# ----------------------------------------------------------------------------
# Load and featurize
# ----------------------------------------------------------------------------
def load(path):
    f = open(path)
    rd = csv.DictReader(f)
    rows = list(rd)
    skip = set(CATEGORICAL) | {"account_id", "snapshot_month", TARGET}
    numeric = [c for c in rd.fieldnames if c not in skip]
    levels = {c: sorted({r[c] for r in rows}) for c in CATEGORICAL}
    names = list(numeric)
    for c in CATEGORICAL:
        names += [f"{c}={lev}" for lev in levels[c]]

    def featurize(r):
        x = [float(r[c]) for c in numeric]
        for c in CATEGORICAL:
            x += [1.0 if r[c] == lev else 0.0 for lev in levels[c]]
        return x

    X = [featurize(r) for r in rows]
    y = [int(r[TARGET]) for r in rows]
    return X, y, names, len(numeric)


# ----------------------------------------------------------------------------
# Standardize the numeric block (one-hot columns are left as 0/1)
# ----------------------------------------------------------------------------
def fit_scaler(X, k):
    n = len(X)
    means, stds = [0.0] * k, [1.0] * k
    for j in range(k):
        col = [X[i][j] for i in range(n)]
        m = sum(col) / n
        var = sum((v - m) ** 2 for v in col) / n
        means[j], stds[j] = m, math.sqrt(var) or 1.0
    return means, stds


def apply_scaler(X, k, means, stds):
    return [[(x[j] - means[j]) / stds[j] if j < k else x[j]
             for j in range(len(x))] for x in X]


# ----------------------------------------------------------------------------
# Logistic regression by gradient descent, with positive-class weighting
# ----------------------------------------------------------------------------
def sigmoid(z):
    if z < -35:
        return 0.0
    if z > 35:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def train(X, y, lr=0.1, epochs=60, l2=0.001, batch=128):
    # minibatch stochastic gradient descent, scales to the panel's many rows
    n, d = len(X), len(X[0])
    n_pos = sum(y) or 1
    pos_w = (n - n_pos) / n_pos          # up-weight the rare churn class
    w, b = [0.0] * d, 0.0
    order = list(range(n))
    for _ in range(epochs):
        random.shuffle(order)
        for start in range(0, n, batch):
            bi = order[start:start + batch]
            gw, gb = [0.0] * d, 0.0
            for i in bi:
                z = b + sum(w[j] * X[i][j] for j in range(d))
                err = sigmoid(z) - y[i]
                e = err * (pos_w if y[i] == 1 else 1.0)
                for j in range(d):
                    gw[j] += e * X[i][j]
                gb += e
            m = len(bi)
            for j in range(d):
                w[j] -= lr * (gw[j] / m + l2 * w[j])
            b -= lr * gb / m
    return w, b


def predict(X, w, b):
    return [sigmoid(b + sum(w[j] * x[j] for j in range(len(x)))) for x in X]


# ----------------------------------------------------------------------------
# Metrics
# ----------------------------------------------------------------------------
def auc(scores, y):
    pos = [s for s, t in zip(scores, y) if t == 1]
    neg = [s for s, t in zip(scores, y) if t == 0]
    if not pos or not neg:
        return float("nan")
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def confusion(scores, y, thr):
    tp = fp = tn = fn = 0
    for s, t in zip(scores, y):
        pred = 1 if s >= thr else 0
        if pred and t:
            tp += 1
        elif pred and not t:
            fp += 1
        elif not pred and t:
            fn += 1
        else:
            tn += 1
    return tp, fp, tn, fn


def stratified_split(y, test_frac=0.30):
    idx0 = [i for i, t in enumerate(y) if t == 0]
    idx1 = [i for i, t in enumerate(y) if t == 1]
    random.shuffle(idx0)
    random.shuffle(idx1)
    n0 = int(len(idx0) * test_frac)
    n1 = int(len(idx1) * test_frac)
    test = set(idx0[:n0] + idx1[:n1])
    train_idx = [i for i in range(len(y)) if i not in test]
    return train_idx, sorted(test)


def stratified_folds(y, k=5):
    idx0 = [i for i, t in enumerate(y) if t == 0]
    idx1 = [i for i, t in enumerate(y) if t == 1]
    random.shuffle(idx0)
    random.shuffle(idx1)
    folds = [[] for _ in range(k)]
    for i, idx in enumerate(idx0):
        folds[i % k].append(idx)
    for i, idx in enumerate(idx1):
        folds[i % k].append(idx)
    return folds


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    X, y, names, k = load(PATH)
    print(f"Loaded {len(X)} rows, {sum(y)} churned "
          f"({sum(y)/len(y)*100:.1f}%), {len(names)} features\n")

    # ---- 5-fold cross-validated AUC (the stable headline metric) ----
    folds = stratified_folds(y, 5)
    cv_aucs = []
    for f in range(5):
        test_idx = set(folds[f])
        tr = [i for i in range(len(y)) if i not in test_idx]
        te = sorted(test_idx)
        means, stds = fit_scaler([X[i] for i in tr], k)
        Xtr = apply_scaler([X[i] for i in tr], k, means, stds)
        Xte = apply_scaler([X[i] for i in te], k, means, stds)
        w, b = train(Xtr, [y[i] for i in tr])
        cv_aucs.append(auc(predict(Xte, w, b), [y[i] for i in te]))
    print(f"Cross-validated ROC AUC: {sum(cv_aucs)/len(cv_aucs):.3f} "
          f"(folds: {', '.join(f'{a:.3f}' for a in cv_aucs)})\n")

    # ---- single held-out test set for a confusion matrix ----
    tr, te = stratified_split(y, 0.30)
    means, stds = fit_scaler([X[i] for i in tr], k)
    Xtr = apply_scaler([X[i] for i in tr], k, means, stds)
    Xte = apply_scaler([X[i] for i in te], k, means, stds)
    w, b = train(Xtr, [y[i] for i in tr])
    scores = predict(Xte, w, b)
    yte = [y[i] for i in te]

    thr = 0.5
    tp, fp, tn, fn = confusion(scores, yte, thr)
    acc = (tp + tn) / len(yte)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    print(f"Held-out test set: {len(yte)} accounts, {sum(yte)} churned")
    print(f"  threshold {thr}")
    print(f"  accuracy   {acc:.3f}")
    print(f"  precision  {prec:.3f}   (of accounts we flag, how many really churn)")
    print(f"  recall     {rec:.3f}   (of churners, how many we catch)")
    print(f"  F1         {f1:.3f}")
    print(f"  test AUC   {auc(scores, yte):.3f}")
    print(f"  confusion: TP={tp} FP={fp} TN={tn} FN={fn}\n")

    # ---- risk deciles: does the model concentrate churn at the top? ----
    paired = sorted(zip(scores, yte), key=lambda t: t[0], reverse=True)
    total_churn = sum(yte) or 1
    base_rate = total_churn / len(yte)
    print("Risk deciles on the held-out test set (highest risk first):")
    print("  decile  accounts  churned  churn_rate   lift   cum_churn_captured")
    cum, nb = 0, 10
    size = len(paired) // nb
    for db in range(nb):
        chunk = paired[db * size:] if db == nb - 1 else paired[db * size:(db + 1) * size]
        ch = sum(t for _, t in chunk)
        cum += ch
        rate = ch / len(chunk)
        print(f"  {db+1:>5}  {len(chunk):>8}  {ch:>7}  {rate*100:>8.1f}%  {rate/base_rate:>5.1f}x  "
              f"{cum/total_churn*100:>15.1f}%")
    print()

    # ---- which signals drive the prediction (standardized coefficients) ----
    ranked = sorted(zip(names, w), key=lambda t: abs(t[1]), reverse=True)
    print("Top 10 drivers (standardized logistic coefficients):")
    for name, coef in ranked[:10]:
        direction = "raises churn risk" if coef > 0 else "lowers churn risk"
        print(f"  {coef:+.3f}  {name:32s} {direction}")


if __name__ == "__main__":
    main()
