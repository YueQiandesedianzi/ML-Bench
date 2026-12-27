"""Shared, standalone engine for the Jin Tg ablation study and its synthetic twin.

The input schema, grouping and estimators are fixed. No user code, arbitrary
spreadsheets or external paths are accepted. Plans can be checked without ML
dependencies. All per-row results returned by run() are private by default.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
import json
import math
from pathlib import Path
import platform


EXPECTED = "38ae2387c9ccb375768ffb12abedeb05c8d21d0db3f02210151f3698eb21e683"
MAX_FITS = 4_000
CUTOFF = 273.15
# The spelling and order match the original encoded workbook, even for typos.
COLUMNS = [
    "CHS", "R", "poly_MW", "Aggregation steps_2stpes", "Aggregation steps_half stpes",
    "Aggregation steps_1stpes", "step1_temperature", "step2_temperature", "catalyst",
    "solvent", "Molding method_Casting", "Molding method_Vulcanization",
    "Test_methods_DSC", "Test_methods_DMA", "ploy_PEOE_VSA7", "ploy_PEOE_VSA10",
    "poly_Kappa3", "poly_ISF", "poly_NPR1", "poly_EState_VSA2", "iso_CH3", "iso_CH2",
    "iso_SP3", "iso_Aromatic_Rings", "iso_NPR2", "ce_CH", "ce_C", "ce_Molwt",
    "ce_RotBonds", "ce_Saturated_Rings", "ce_NPR1", "ce_HBA", "ce_EState_VSA4",
]
COLS = {
    "M1": [0, 1, 2, *range(14, 33)],
    "M1-Test": [0, 1, 2, *range(12, 33)],
    "M1-Process": [*range(12), *range(14, 33)],
    "M2": list(range(33)),
}


def default_plan():
    return {
        "schema": "mlbench.pilot/1", "split_seeds": [11, 29, 47, 71, 101],
        "model_seeds": [7, 19, 41], "folds": 5, "models": ["ridge", "gbr", "rf"],
        "k": [0, 3, 6, 9, 12, 15, 19], "groups": list(COLS), "interaction": True,
    }


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _variants(p):
    # K19 and M2 have exactly the same ordered columns. Fit once.
    return (p["groups"] + [f"K{k}" for k in p["k"] if k != 19]
            + (["M2+cross"] if p["interaction"] else [])
            + [f"D{i}" for i in p.get("drop", [])])


def _replicas(p):
    return [(model, seed) for model in p["models"]
            for seed in ([None] if model == "ridge" else p["model_seeds"])]


def _fits(p):
    return len(_replicas(p)) * len(_variants(p)) * p["folds"] * len(p["split_seeds"])


def validate(plan):
    keys = set(default_plan())
    _require(type(plan) is dict and set(plan) in (keys, keys | {"drop"})
             and plan["schema"] == "mlbench.pilot/1", "实验计划字段或版本不符。")
    for key, allowed, limit in (
        ("split_seeds", range(2**32), 100), ("model_seeds", range(2**32), 100),
        ("k", range(20), 20), ("drop", range(33), 33),
        ("models", ("ridge", "gbr", "rf"), 3), ("groups", COLS, 4),
    ):
        seq = plan.get(key, [])
        kind = int if isinstance(allowed, range) else str
        _require(type(seq) is list and (seq or key in ("k", "drop")) and len(seq) <= limit
                 and all(type(v) is kind and v in allowed for v in seq) and len(set(seq)) == len(seq),
                 f"请检查 {key} 是否缺失、重复、类型错误或越界。")
    _require(type(plan["folds"]) is int and 3 <= plan["folds"] <= 10, "折数须为 3 至 10 的整数。")
    _require(type(plan["interaction"]) is bool, "交互项开关须为布尔值。")
    _require("M2" in plan["groups"], "必须保留全量对照 M2。")
    _require(_fits(plan) <= MAX_FITS, f"单次最多 {MAX_FITS} 次拟合，请减少实验组合。")
    return deepcopy(plan)


def estimate(plan):
    return _fits(validate(plan))


def _data(workbook):
    if workbook is not None:
        _require(type(workbook) is bytes and sha256(workbook).hexdigest() == EXPECTED,
                 "SHA-256 不匹配，请选择作者原始 Supporting-Dataset.xlsx。")
    import numpy as np

    if workbook is None:
        # The generator is independent of split/model seeds. Repeated rows
        # share composition and descriptors but differ in measurement method.
        rng = np.random.default_rng(116)
        x = np.repeat(rng.normal(size=(60, 33)), 2, axis=0)
        x[:, 0] = 0.28 + 0.09 * x[:, 0]
        x[:, 1] = 1.05 + 0.05 * x[:, 1]
        x[:, 12] = np.arange(len(x)) % 2
        x[:, 13] = 1 - x[:, 12]
        y = 250 + 60*x[:, 0] + 9*x[:, 13] + 8*x[:, 18] + rng.normal(0, 2, len(x))
        return x, y, "synthetic", sha256(x.tobytes() + y.tobytes()).hexdigest()

    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(workbook), read_only=True, data_only=True)
    try:
        rows = iter(wb["sheet1"].values)
        _require(list(next(rows)) == COLUMNS + ["Tg", "is_AL"], "工作簿字段不匹配。")
        raw = np.asarray(list(rows), dtype=float)
    finally:
        wb.close()
    _require(raw.shape == (130, 35) and np.isfinite(raw).all(), "工作表不完整。")
    orig = raw[raw[:, 34] == 0]
    _require(len(orig) == 121, "原始样本数量不符。")
    return orig[:, :33], orig[:, 33], "jin_encoded_121", EXPECTED


def _split(x, y, groups, plan, seed):
    import numpy as np
    from sklearn.feature_selection import f_regression
    from sklearn.model_selection import GroupKFold

    cv = GroupKFold(n_splits=plan["folds"], shuffle=True, random_state=seed)
    folds = np.full(len(y), -1)
    selections = []
    for f, (train, val) in enumerate(cv.split(x, groups=groups)):
        _require(not set(groups[train]) & set(groups[val]) and (folds[val] == -1).all(),
                 "分组跨折或重复留出。")
        folds[val] = f
        # No validation labels are seen during ranking. Break ties in original
        # column order and restore that order before fitting every estimator.
        score, _ = f_regression(x[train, 14:33], y[train], force_finite=True)
        ranking = (np.argsort(-score, kind="stable") + 14).tolist()
        keep = {key: COLS[key].copy() for key in plan["groups"]}
        for k in plan["k"]:
            if k != 19:
                keep[f"K{k}"] = list(range(14)) + sorted(ranking[:k])
        if plan["interaction"]:
            keep["M2+cross"] = list(range(34))
        for j in plan.get("drop", []):
            # Always branch from raw M2. No descendant feature can leak back.
            keep[f"D{j}"] = [i for i in COLS["M2"] if i != j]
        selections.append({"fold": f, "indices": keep, "ranked": [COLUMNS[j] for j in ranking]})
    _require((folds >= 0).all(), "存在未留出的行。")
    return {"split_seed": seed, "fold_for_row": folds.tolist(), "selections": selections}


def _prepare(plan, workbook):
    x, y, source, digest = _data(workbook)
    import numpy as np
    from threadpoolctl import threadpool_limits

    groups = np.unique(x[:, COLS["M1"]], axis=0, return_inverse=True)[1].ravel()
    with threadpool_limits(limits=1):
        splits = [_split(x, y, groups, plan, seed) for seed in plan["split_seeds"]]
    libs = ["numpy", "scipy", "scikit-learn", "joblib", "threadpoolctl"]
    if workbook is not None:
        libs.append("openpyxl")
    meta = {
        "source": source, "data_sha256": digest,
        "code_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "plan_sha256": sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest(),
        "columns": COLUMNS + ["CHS*R"], "variants": _variants(plan),
        "versions": {name: version(name) for name in libs},
        "python": platform.python_version(), "platform": platform.system(),
        "samples": len(y), "groups": len(set(groups)), "high_Tg": int((y > CUTOFF).sum()),
        "fits": _fits(plan),
    }
    return x, y, meta, splits


def _learner(model, seed):
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if model == "ridge":
        return make_pipeline(StandardScaler(), Ridge(alpha=1.0, solver="svd"))
    if model == "gbr":
        return GradientBoostingRegressor(n_estimators=80, learning_rate=.05, max_depth=2,
                                         min_samples_leaf=3, subsample=.8, random_state=seed)
    if model == "rf":
        return RandomForestRegressor(n_estimators=64, min_samples_leaf=2, random_state=seed, n_jobs=1)
    raise ValueError("不支持该模型。")


def _fit(x, y, split, model, seed):
    import numpy as np
    from threadpoolctl import threadpool_limits

    folds = np.asarray(split["fold_for_row"])
    scores, oof = [], []
    sid = split["split_seed"]
    with threadpool_limits(limits=1):
        for key in split["selections"][0]["indices"]:
            pred = np.full(len(y), np.nan)
            for item in split["selections"]:
                val = folds == item["fold"]
                columns = item["indices"][key]
                estimator = _learner(model, seed)
                estimator.fit(x[~val][:, columns], y[~val])
                pred[val] = estimator.predict(x[val][:, columns])
            _require(np.isfinite(pred).all(), "折外预测不完整。")
            err = pred - y
            high = err[y > CUTOFF]
            scores.append(dict(
                model=model, variant=key, split=sid, seed=seed, n_features=len(columns),
                rmse=float(np.sqrt(np.mean(err**2))), mae=float(np.mean(abs(err))),
                r2=1-float(np.sum(err**2)/np.sum((y-y.mean())**2)),
                high=float(np.sqrt(np.mean(high**2))) if len(high) else None,
            ))
            oof.extend([model, key, sid, seed, i, int(folds[i]), float(y[i]), float(pred[i])]
                       for i in range(len(y)))
    return scores, oof


def run(plan, workbook=None, jobs=1):
    """Evaluate the validated plan on synthetic rows or the exact original XLSX bytes."""
    p = validate(plan)
    _require(type(jobs) is int and 1 <= jobs <= 8, "并行数须为 1 至 8 的整数。")
    x, y, meta, folds = _prepare(p, workbook)
    import numpy as np
    from joblib import Parallel, delayed

    design = np.column_stack((x, x[:, 0] * x[:, 1]))
    batches = Parallel(n_jobs=jobs)(
        delayed(_fit)(design, y, split, model, seed)
        for split in folds for model, seed in _replicas(p)
    )
    return dict(plan=p, meta=meta, folds=folds,
                scores=[row for scores, _ in batches for row in scores],
                oof=[row for _, oof in batches for row in oof])


def _finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def _verify(result, workbook):
    plan = validate(result["plan"])
    _, y, meta, folds = _prepare(plan, workbook)
    for key in meta.keys() - {"versions", "platform", "python"}:
        _require(result["meta"][key] == meta[key], f"来源或计划不一致，检查 {key}。")
    _require(json.dumps(folds, sort_keys=True) == json.dumps(result["folds"], sort_keys=True),
             "划分、列集或排序不一致。")
    assignments = {s["split_seed"]: s["fold_for_row"] for s in folds}
    widths = {v: len(cols) for v, cols in folds[0]["selections"][0]["indices"].items()}
    expected = {(m, v, s, b) for m, b in _replicas(plan) for s in assignments for v in widths}
    rows = defaultdict(dict)
    for m, v, s, b, idx, fold, label, prediction in result["oof"]:
        key = (m, v, s, b)
        _require(type(s) is int and (b is None or type(b) is int) and key in expected
                 and type(idx) is int and 0 <= idx < len(y) and idx not in rows[key],
                 "未知配置、无效行号或重复预测。")
        _require(type(fold) is int and fold == assignments[s][idx] and _finite(label)
                 and label == y[idx] and _finite(prediction), "折号、真值或预测异常。")
        rows[key][idx] = prediction
    _require(rows.keys() == expected and all(len(r) == len(y) for r in rows.values()),
             "缺少折外预测。")
    # Independent scalar recomputation from aligned OOF values, no refitting.
    target = y.tolist()
    mean_y = math.fsum(target) / len(y)
    total = math.fsum((t - mean_y)**2 for t in target)
    for score in result["scores"]:
        key = tuple(score[k] for k in ("model", "variant", "split", "seed"))
        _require(type(key[2]) is int and (key[3] is None or type(key[3]) is int)
                 and key in expected and score["n_features"] == widths[key[1]], "评分组合或列数异常。")
        expected.remove(key)
        err = [rows[key][i] - t for i, t in enumerate(target)]
        sse = math.fsum(e*e for e in err)
        high = [e*e for t, e in zip(target, err) if t > CUTOFF]
        checks = dict(rmse=math.sqrt(sse/len(err)), mae=math.fsum(map(abs, err))/len(err),
                      r2=1 - sse/total, high=math.sqrt(math.fsum(high)/len(high)) if high else None)
        for name, value in checks.items():
            actual = score[name]
            _require(actual is None if value is None else
                     _finite(actual) and math.isclose(value, actual, abs_tol=1e-8, rel_tol=0),
                     f"折外预测复算不一致，检查 {name}。")
    _require(not expected, "缺少评分。")
    return True


def verify(result, workbook=None):
    """Check alignment and independently rescore OOF predictions. Does not attest authorship."""
    try:
        return _verify(result, workbook)
    except (KeyError, IndexError, TypeError, OverflowError) as exc:
        raise ValueError("结果结构或数值无效。") from exc
