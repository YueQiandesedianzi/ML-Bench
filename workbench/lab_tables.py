"""Archive V5 synthetic replays and browser-only table validation.

Regression metrics come from the same bundled fixture as the V5 renderer.
For an imported table only column positions, types, a digest and aggregate
measurements are accepted. All file handling and all fitting stay in the tab.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import re


FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
MODELS = {
    "ridge": "岭回归", "rf": "随机森林", "svr": "支持向量回归", "extra": "极端随机树",
    "lr": "线性回归", "hist": "梯度提升树", "lasso": "Lasso 回归", "net": "弹性网络",
    "tree": "决策树", "knn": "近邻回归", "krr": "核岭回归", "gpr": "高斯过程",
    "localmlp": "表格 MLP",
}
PREP = {
    "base": "默认预处理", "poly": "二次多项式", "robust": "稳健缩放", "range": "区间缩放",
    "pca": "PCA 降维", "quant": "分位数变换", "norm": "L2 归一化", "select": "特征筛选",
}
CV = ("3", "5", "10", "loo")
PROFILES = {f"{ratio}-{folds}" for ratio in (50, 60, 70) for folds in CV}
DEMO_TARGETS = {
    2: ("多元醇分子量", "g/mol"), 3: ("硬段含量", "%"), 4: ("NCO/OH 比", ""),
    5: ("固化温度", "°C"), 6: ("固化时间", "h"), 8: ("拉伸强度", "MPa"),
}


def _require(ok):
    if not ok:
        raise ValueError("表格方案或结果无效，请检查数据、划分和积木设置。")


def _keys(obj, names):
    _require(type(obj) is dict and set(obj) == set(names.split()))


def _integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi


def _number(x):
    return type(x) in (int, float) and abs(x) <= 1e308 and math.isfinite(x)


@lru_cache(maxsize=12)
def _fixture(profile):
    # Read exactly one JSON assignment. No JS execution or client-selected path.
    _require(isinstance(profile, str) and profile in PROFILES)
    path = FRONTEND / f"bench-v5-toy-{profile[:2]}.js"
    prefix = f'SETS["{profile}"] = '
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith(prefix):
                return json.loads(line[len(prefix):].strip().removesuffix(";"))
    raise ValueError("当前划分缺少示例结果。")


def _regression(snap, p):
    _keys(p, "profile rounds baseId selectedId draft step slot metric diffOnly")
    _require(snap["source"] == "demo" and snap["variant"] in ("dev", "oof"))
    _require(snap["tab"] in ("map", "guide", "compare"))
    _require(_integer(p["step"], 1, 3) and p["slot"] in ("s", "m", "p"))
    _require(type(p["diffOnly"]) is bool and p["metric"] in ("rmse", "r2", "mae"))
    rows = p["rounds"]
    _require(type(rows) is list and 1 <= len(rows) <= 512)
    _require(_integer(p["baseId"], 1, len(rows)) and _integer(p["selectedId"], 0, len(rows)))
    for i, row in enumerate(rows, 1):
        _keys(row, "id m p parent")
        _require(_integer(row["id"], i, i))
        _require(_integer(row["parent"], min(1, i - 1), i - 1))
        _valid_pair(row)
    active = rows[p["baseId"] - 1]
    if p["draft"] is not None:
        active = p["draft"]
        _keys(active, "m p parent")
        _valid_pair(active)
        _require(not p["selectedId"] and _integer(active["parent"], p["baseId"], p["baseId"]))
    elif p["selectedId"]:
        active = rows[p["selectedId"] - 1]
        _require(active["parent"] == p["baseId"])
    _require(active["m"] == snap["model"])
    return active


def _valid_pair(row):
    _require(type(row["m"]) is str and row["m"] in MODELS and row["m"] != "localmlp")
    _require(type(row["p"]) is str and row["p"] in PREP)


def _quick(snap, p):
    _keys(p, "profile digest cv group target chosen types x y focus method")
    _require(snap["source"] in ("demo", "import") and snap["variant"] == "oof")
    _require(snap["model"] in ("ridge", "knn", "localmlp"))
    _require(snap["tab"] in ("fields", "assoc", "table", "try"))
    _require(p["cv"] in CV and p["method"] in ("pearson", "spearman"))
    kinds = p["types"]
    _require(type(kinds) is list and 1 <= len(kinds) <= 200)
    _require(all(t in ("number", "id", "text", "category", "date") for t in kinds))
    for key in ("target", "group", "focus", "x", "y"):
        _require(_integer(p[key], -1 if key in ("target", "group") else 0, len(kinds) - 1))
    _require(p["target"] == -1 or (p["target"] != p["group"] and kinds[p["target"]] == "number"))
    chosen = p["chosen"]
    _require(type(chosen) is list and len(chosen) <= len(kinds))
    _require(all(_integer(i, 0, len(kinds)-1) and kinds[i] == "number"
                 and i not in (p["target"], p["group"]) for i in chosen))
    _require(len(set(chosen)) == len(chosen))
    _require(type(p["digest"]) is str and re.fullmatch(r"[0-9a-f]{64}", p["digest"]))
    if snap["source"] == "demo":
        _require(p["digest"] == _fixture(p["profile"])["dataset"])
        _require(len(kinds) == 9 and p["group"] == 1 and p["target"] in DEMO_TARGETS)
        _require(all(i in DEMO_TARGETS for i in chosen))


def snapshot(data):
    _keys(data, "canvas source model variant tab plan")
    p = data["plan"]
    _require(type(p) is dict and type(p.get("profile")) is str and p["profile"] in PROFILES)
    if data["canvas"] == "regression":
        _regression(data, p)
    else:
        _require(data["canvas"] == "quick")
        _quick(data, p)
    return data


def _scores(row):
    keys = ("rmse", "mae", "r2")
    _require(all(_number(row[k]) for k in keys))
    _require(0 <= row["mae"] <= row["rmse"] * (1 + 1e-12) and row["r2"] <= 1)
    return {k: row[k] for k in keys}


def _replay(snap, output, demo):
    p = snap["plan"]
    _require(output == {} and p["selectedId"] and p["draft"] is None)
    chosen = p["rounds"][p["selectedId"] - 1]
    model, prep, scope = chosen["m"], chosen["p"], snap["variant"]
    key = model + "-" + prep
    _require(key in demo["scores"])
    sample_count = len(demo[scope]["ids"])
    scope_name = "折外验证" if scope == "oof" else "开发验证"
    ratio = demo["pct"]
    folds = demo["foldCount"]
    cv = f"留一配方（{folds} 折）" if demo["cv"] == "loo" else f"{folds} 折"
    row = dict(model=model, variant=scope, label=PREP[prep] + " · " + scope_name,
               n_features=len(demo["numeric"]) + len(demo["categorical"]),
               **_scores(demo["scores"][key][scope]))
    meta = dict(canvas="regression", modelLabel=MODELS[model], dataset="模拟拉伸强度 · 预计算",
                source="demo", protocol=f"{ratio}/{80-ratio}/20 · {cv} · {scope_name}",
                samples=sample_count, groups=sample_count // 3, folds=folds, unit="MPa",
                compareKey=f"replay:{demo['dataset']}:{demo['split']}:{p['profile']}:{scope}:{demo['version']}")
    return f"{MODELS[model]} · {PREP[prep]}（预计算）", row, meta, {}


@lru_cache(maxsize=1)
def _synthetic_rows():
    # Read the existing literal instead of retaining a second copy of the table.
    prefix = "const SAMPLE="
    with (FRONTEND / "bench-v5.js").open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith(prefix):
                return json.JSONDecoder().raw_decode(line, len(prefix))[0]["rows"]
    raise ValueError("当前版本缺少内置示例。")


def _check_demo(output, demo, target):
    # Mirror trainTable() order and localRun()'s missing-target filter. Never
    # consult an uploaded file or accept observed values from the client.
    ids = set(demo["oof"]["ids"])
    rows = [r for r in _synthetic_rows() if r[0] in ids and r[target] != ""]
    n = len(rows)
    _require(n == output["samples"] and len({r[1] for r in rows}) == output["groups"])
    pred = output["demoPred"]
    _require(type(pred) is list and len(pred) == n and all(_number(x) for x in pred))
    actual = [float(r[target]) for r in rows]
    mean = sum(actual) / n
    errors = [abs(a - b) for a, b in zip(actual, pred)]
    sse = sum(x * x for x in errors)
    sst = sum((a - mean)**2 for a in actual)
    _require(math.isfinite(sse) and sst > 0)
    expected = dict(rmse=math.sqrt(sse / n), mae=sum(errors) / n, r2=1 - sse / sst)
    for key, score in _scores(output).items():
        _require(math.isclose(score, expected[key], rel_tol=1e-9, abs_tol=1e-9))


def _validation(snap, output, demo):
    p = snap["plan"]
    model, imported = snap["model"], snap["source"] == "import"
    _require(snap["tab"] == "try" and p["target"] >= 0 and 1 <= len(p["chosen"]) <= 15)
    _keys(output, "rmse mae r2 samples groups" + ("" if imported else " demoPred"))
    n, groups = output["samples"], output["groups"]
    _require(_integer(n, 4, 2000) and _integer(groups, 2, n))
    _require(p["group"] != -1 or n == groups)
    folds = groups if p["cv"] == "loo" else int(p["cv"])
    _require(folds <= min(500, groups))
    cv = f"留一法（{folds} 折）" if p["cv"] == "loo" else f"{folds} 折"
    group = "逐行" if p["group"] == -1 else f"按第 {p['group']+1} 列分组"
    target, unit = (f"第 {p['target']+1} 列", "") if imported else DEMO_TARGETS[p["target"]]
    dataset = "本地表格" if imported else "模拟训练集"
    # Validation of imported tables never accepts row data, identifiers or headers.
    # Target and grouping overrides can change the set and assignment of eligible rows.
    signature = [snap["source"], p["digest"], p["target"], p["types"][p["target"]],
                 p["group"], p["types"][p["group"]] if p["group"] != -1 else None,
                 n, groups, p["cv"], 42]
    extra = {}
    if not imported:
        _check_demo(output, demo, p["target"])
        signature.append(demo["oof"]["ids"])
        extra["demoPred"] = output["demoPred"]
    fingerprint = sha256(json.dumps(signature).encode()).hexdigest()
    row = dict(model=model, variant="oof", label=f"{len(p['chosen'])} 列 · {target}",
               n_features=len(p["chosen"]), **_scores(output))
    meta = dict(canvas="quick", modelLabel=MODELS[model], dataset=f"{dataset} · {target}",
                source=snap["source"], protocol=f"{group} · {cv}", samples=n, groups=groups,
                folds=folds, splitSeed=42, unit=unit, compareKey="quick:v1:" + fingerprint)
    return f"{MODELS[model]} · 快速验证（{len(p['chosen'])} 列）", row, meta, extra


def evaluate(snap, output):
    snap = snapshot(snap)
    fixture = _fixture(snap["plan"]["profile"])
    fn = _replay if snap["canvas"] == "regression" else _validation
    title, row, meta, extra = fn(snap, output, fixture)
    # Fixed fields only. Never echo user-provided file names or export titles.
    text = ("model,variant,samples,groups,folds,rmse,mae,r2,unit\r\n"
            f"{row['model']},{row['variant']},{meta['samples']},{meta['groups']},{meta['folds']},"
            f"{row['rmse']},{row['mae']},{row['r2']},{meta['unit']}\r\n")
    files = {"metrics.csv": base64.b64encode(text.encode("utf-8-sig")).decode("ascii")}
    return title, dict(summary=[row], meta=meta, files=files, **extra)
