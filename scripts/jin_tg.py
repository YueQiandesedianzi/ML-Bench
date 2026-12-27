"""Paired feature and training-pool ablations for Jin et al., DOI 10.1016/j.cej.2026.181677.

Local teaching experiment with a GBR, not the paper's fitted model
or split. Read the authors' encoded workbook and print aggregate scores only.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.model_selection import KFold, RandomizedSearchCV, train_test_split

from workbench.metrics import r2, rmse

SHA256 = "38ae2387c9ccb375768ffb12abedeb05c8d21d0db3f02210151f3698eb21e683"
CUTOFF = 273.15  # kelvin
# Zero-based positions in the exact workbook checked below. Never include Tg or is_AL.
BASE = np.r_[0:3, 14:33]  # composition and chemical descriptors
WITH_METHOD = np.r_[0:3, 12:33]  # plus DSC/DMA
FULL = np.arange(33)  # plus processing
MODELS = (
    # name, features, add supplementary samples, weight high-Tg samples
    ("M1", BASE, False, False),
    ("M1-Test", WITH_METHOD, False, False),
    ("M1-Process", np.r_[0:12, 14:33], False, False),
    ("M2", FULL, False, False),
    ("M3", FULL, True, False),
    ("M4", FULL, True, True),
)


def load(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Expected the original Jin et al. Supporting-Dataset.xlsx, SHA-256 " + SHA256)
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = iter(book["sheet1"].values)
        columns = next(rows)
        data = np.asarray(list(rows), dtype=float)
    finally:
        book.close()
    if data.shape != (130, 35) or columns[-2:] != ("Tg", "is_AL") or not np.isfinite(data).all():
        raise ValueError("Unexpected table layout or missing values")
    return data[:, :33], data[:, 33], data[:, 34] == 1


def splits(x, y, extra):
    # Group on the smallest model's inputs, even when process or test methods differ.
    _, groups = np.unique(x[:, BASE], axis=0, return_inverse=True)
    groups = groups.ravel()
    # Keep even the original members of groups shared with extra training data out of test.
    eligible = np.setdiff1d(groups[~extra], groups[extra])
    high = np.isin(eligible, groups[y > CUTOFF])
    n_test = round(0.2 * len(np.unique(groups[~extra])))
    for seed in range(42, 142):
        _, held_out = train_test_split(eligible, test_size=n_test, stratify=high, random_state=seed)
        test = np.isin(groups, held_out)
        if extra[test].any() or not (y[test] > CUTOFF).any():
            raise ValueError("Invalid test partition")
        yield seed, test


def evaluate(x, y, extra, *, params=None, partitions=None):
    if params is None:
        params = dict(loss="squared_error", n_estimators=100, learning_rate=0.05, max_depth=2, min_samples_leaf=3)
    if partitions is None:
        partitions = splits(x, y, extra)
    scores = {name: [] for name, *_ in MODELS}
    sizes = []
    for seed, test in partitions:
        truth = y[test]
        high = truth > CUTOFF
        sizes.append((len(truth), int(high.sum())))
        for name, cols, supplement, weighted in MODELS:
            train = ~test if supplement else ~test & ~extra
            target = y[train]
            weights = np.where(target > CUTOFF, 15.0, 1.0) if weighted else None
            model = GradientBoostingRegressor(random_state=seed, **params)
            model.fit(x[train][:, cols], target, sample_weight=weights)
            pred = model.predict(x[test][:, cols])
            scores[name].append((
                r2(truth.tolist(), pred.tolist()),
                rmse(truth.tolist(), pred.tolist()),
                rmse(truth[high].tolist(), pred[high].tolist()),
            ))
    return scores, sizes


# Discrete samples from the ranges in the Supporting Information. The authors'
# actual draw, random seed and selected configuration are not specified.
SEARCH = {
    "n_estimators": [1500, 2000, 2500, 3000],
    "learning_rate": [0.02, 0.04, 0.06, 0.09],
    "max_depth": list(range(2, 8)),
    "min_samples_split": [8, 12, 16, 20],
    "min_samples_leaf": [7, 8, 9, 10],
    "subsample": [0.7, 0.8, 0.9],
    "max_features": ["sqrt", "log2"],
    "loss": ["huber", "quantile"],
    "alpha": [0.90, 0.925, 0.95],
    "min_impurity_decrease": [0.007, 0.008, 0.009, 0.010],
}


def row_split(extra):
    original = np.flatnonzero(~extra)
    train, test = train_test_split(original, test_size=0.2, random_state=42)
    mask = np.zeros(len(extra), dtype=bool)
    mask[test] = True
    return train, mask


def search_demo(x, y, extra):
    train, test = row_split(extra)
    # Choose one configuration on the original M2 training pool only. For the
    # ablations keep the same tree settings, split and weight threshold.
    search = RandomizedSearchCV(
        GradientBoostingRegressor(random_state=42), SEARCH, n_iter=8, random_state=42,
        cv=KFold(n_splits=5, shuffle=True, random_state=42),
        scoring="neg_root_mean_squared_error", n_jobs=3, error_score="raise", refit=False,
    )
    search.fit(x[train], y[train])
    print("M2 training CV RMSE (K):", round(-search.best_score_, 3), search.best_params_)
    scores, sizes = evaluate(x, y, extra, params=search.best_params_, partitions=[(42, test)])
    print(f"Original train n={len(train)}, test n={sizes[0][0]}, high Tg n={sizes[0][1]}")
    print("Model\tR²\tRMSE (K)\tHigh-Tg RMSE (K)\tTest rows with input also in train")
    for name, cols, supplement, _ in MODELS:
        fit = ~test if supplement else ~test & ~extra
        seen = set(map(tuple, x[fit][:, cols]))
        overlap = sum(tuple(row) in seen for row in x[test][:, cols])
        print(name, *(f"{v:.3f}" for v in scores[name][0]), overlap, sep="\t")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--search", action="store_true", help="Single row split with a training-only GBR search")
    args = parser.parse_args()
    if args.search:
        return search_demo(*load(args.workbook))
    scores, sizes = evaluate(*load(args.workbook))
    total, high = zip(*sizes)
    print(f"{len(total)} paired splits, test n={min(total)}–{max(total)}, high Tg n={min(high)}–{max(high)}")
    print("Model\tR²\tRMSE (K)\tHigh-Tg RMSE (K)    [mean ± sample SD]")
    for name, rows in scores.items():
        print(name, *(f"{col.mean():.3f} ± {col.std(ddof=1):.3f}" for col in np.asarray(rows).T), sep="\t")
    for base, variant in (("M1", "M1-Test"), ("M2", "M4")):
        better = np.asarray(scores[variant]) < np.asarray(scores[base])
        print(f"{variant} vs {base} | lower RMSE in {better[:, 1].sum()}/{len(total)} splits"
              f" overall and {better[:, 2].sum()}/{len(total)} at high Tg")


if __name__ == "__main__":
    main()
