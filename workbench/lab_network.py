"""Validate V5 network designs and archive a completed browser worker run.

The Python templates and frozen reference examples are view-only. They cannot
produce a run here. No Python code or file paths are accepted from the client.
"""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct

_TABLE = {"mlp", "deepmlp", "resmlp", "autoencoder", "fttransformer"}
_SEQUENCE = {"cnn1d", "resnet1d", "rnn", "gru", "lstm", "bilstm", "tcn",
             "cnn_lstm", "transformer", "patchtst"}
_ATTENTION = {"transformer", "patchtst", "fttransformer"}
_CONV = {"cnn1d", "cnn2d", "resnet1d", "tcn", "cnn_lstm"}
_WEB = {"conv", "dense", "gru", "tanh", "relu", "head"}
_NAMES = {"conv": "1D CNN", "dense": "全连接", "gru": "GRU", "tanh": "Tanh",
          "relu": "ReLU", "head": "预测头", "lstm": "LSTM", "attention": "Transformer",
          "custom": "自定义算子"}
_WORKER = Path(__file__).resolve().parents[1] / "frontend" / "bench-v5-worker.js"


def _check(condition, message="网络配置或训练记录无效。"):
    if not condition:
        raise ValueError(message)


def _shape(value, keys):
    _check(type(value) is dict and value.keys() == set(keys))


def _number(value):
    return type(value) in (int, float) and abs(value) <= 1e100


def _vector(v, count):
    _check(type(v) is list and len(v) == count and all(_number(x) for x in v))


def _name(value):
    _check(type(value) is str and value.strip() and len(value.encode("utf-16-le")) <= 44
           and all(ord(c) >= 32 for c in value))


def _identifier(value):
    _check(type(value) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", value)
           and value not in ("constructor", "hasOwnProperty", "isPrototypeOf",
                             "propertyIsEnumerable", "toLocaleString", "toString", "valueOf"))


def _design(c):
    # Mirror dlControls in bench-v5.js. A design may be saved even if its model
    # has no browser trainer or reference example.
    _check(type(c) is dict and c.get("schema") == "MLBench.Network/1")
    model = c.get("model")
    _check(type(model) is str and model in _TABLE | _SEQUENCE | {"cnn2d"})
    tasks = ["regression", "classification"]
    if model in _SEQUENCE:
        tasks.append("forecast")
    if model == "autoencoder":
        tasks = ["reconstruction"]
    _check(c.get("task") in tasks)
    options = {
        "input_dim": ([1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 32, 48, 64, 96, 128, 256, 512]
                      if model in _TABLE else [1, 2, 3, 4, 5, 6, 7, 8, 12, 16]),
        "depth": [1, 2, 3, 4], "width": [8, 16, 32, 64, 128],
        "outputs": [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 24, 32, 48, 64, 96, 128],
        "dropout": [0, .05, .1, .2, .3, .4, .5],
        "batch_size": [4, 8, 16, 32, 64, 128], "lr": [.0001, .0003, .001, .003, .01],
        "epochs": [10, 20, 24, 30, 50, 60, 100, 200, 500], "seed": [0, 1, 7, 42, 123, 2026],
    }
    if model not in _TABLE:
        options["length"] = [16, 24, 32, 64, 96, 128, 256, 512]
    if model in _CONV:
        options["kernel"] = [3, 5, 7]
    if model in _ATTENTION:
        options["heads"] = [1, 2, 4, 8]
    if model == "autoencoder":
        options["outputs"] = [c.get("input_dim")]
    _shape(c, {"model", "schema", "task", *options})
    for k, values in options.items():
        _check(_number(c[k]) and c[k] in values)
    _check(c["task"] != "classification" or c["outputs"] >= 2)


def _recipe(plan, training=False):
    _shape(plan, {"schema", "seed", "name", "blocks", "links", "stages"})
    _check(plan["schema"] == "MLBench.Pipeline/1")
    _name(plan["name"])
    _check(type(plan["seed"]) is int and 0 <= plan["seed"] <= 2147483647)
    blocks = plan["blocks"]
    _check(type(blocks) is list and 2 <= len(blocks) <= 7)
    counts = {}
    channels = 1
    for index, b in enumerate(blocks):
        _check(type(b) is dict and type(b.get("kind")) is str)
        kind = b["kind"]
        _shape(b, {"id", "kind", "width", "name", "op"} if kind == "custom" else {"id", "kind", "width"})
        _check(kind in _NAMES and (kind == "head") == (index == len(blocks)-1))
        _check(not training or kind in _WEB, "外部算子只能保存设计方案，不能作为浏览器训练结果归档。")
        _identifier(b["id"])
        _check(b["id"] not in counts)
        if kind == "custom":
            _name(b["name"])
            _identifier(b["op"])
        width = b["width"]
        _check(type(width) is int and width in ([1] if kind == "head" else
               [0] if kind in ("relu", "tanh") else [4, 8, 16]))
        count = {"conv": 3 * channels + 1, "gru": 3 * (channels + width + 2)}.get(kind, channels + 1)
        counts[b["id"]] = width * count
        channels = width or channels
    links = plan["links"]
    _check(type(links) is list and all(x in list(counts)[:-2] for x in links) and len(set(links)) == len(links))
    stages = plan["stages"]
    _check(type(stages) is list and 1 <= len(stages) <= 6)
    for s in stages:
        _shape(s, {"name", "source", "epochs", "lr", "train"})
        _name(s["name"])
        _check(s["source"] in ("pre", "target") and type(s["epochs"]) is int and 1 <= s["epochs"] <= 100)
        _check(_number(s["lr"]) and .00001 <= s["lr"] <= .1)
        train = s["train"]
        _check(type(train) is list and train == [k for k, n in counts.items() if n and k in train])
        _check(not training or train, "不可归档全部冻结的训练阶段。")
    return counts


def _weights(checkpoint, counts):
    _shape(checkpoint, counts)
    for key, size in counts.items():
        _vector(checkpoint[key], size)


def snapshot(data):
    """Snapshots used for chat and branching carry no tensors or sample rows."""
    _shape(data, {"canvas", "source", "model", "variant", "tab", "plan"})
    _check(data["source"] == "demo")
    plan = data["plan"]
    if data["canvas"] == "architecture":
        _shape(plan, {"config", "chart", "series", "theme", "advanced"})
        _design(plan["config"])
        _check(data["model"] == plan["config"]["model"] and data["tab"] in ("setup", "logs"))
        _check(data["variant"] == data["tab"] and plan["chart"] in ("epoch", "prediction"))
        _check(type(plan["series"]) is int and 0 <= plan["series"] < 4)
        _check(type(plan["advanced"]) is bool and plan["theme"] in ("ocean", "plum", "ink"))
    else:
        _check(data["canvas"] == "network" and data["model"] == "pipeline")
        _shape(plan, {"recipe", "start"})
        _recipe(plan["recipe"])
        _check(data["tab"] in ("flow", "results"))
        _check(data["variant"] == "stage-" + str(len(plan["recipe"]["stages"])))
        start = plan["start"]
        if start is not None:
            _shape(start, {"name", "fingerprint"})
            _name(start["name"])
            _check(type(start["fingerprint"]) is str and re.fullmatch("[a-f0-9]{64}", start["fingerprint"]))
            _check(all(b["kind"] in _WEB for b in plan["recipe"]["blocks"]))
    return data


def _fingerprint(recipe, checkpoint):
    """Hash app-specific layer signature followed by little-endian Float64 tensors."""
    blocks = recipe["blocks"]
    signature = [[b["id"], b["kind"], b["width"], b.get("op", "")] for b in blocks]
    digest = sha256(json.dumps(signature, separators=(",", ":")).encode("ascii"))
    for block in blocks:
        weights = checkpoint[block["id"]]
        digest.update(struct.pack(f"<{len(weights)}d", *weights))
    return digest.hexdigest()


def _stream(seed):
    # Same fixed synthetic data and initialisation as bench-v5-worker.js.
    while True:
        seed = (1664525 * seed + 1013904223) % 4294967296
        yield seed / 4294967296


def _initial(recipe, counts):
    rnd = _stream(recipe["seed"])
    result, channels = {}, 1
    for b in recipe["blocks"]:
        width, kind, key = b["width"], b["kind"], b["id"]
        fan = channels * 3 if kind == "conv" else channels
        n = 3 * width * (channels + width) if kind == "gru" else width * fan
        bound = 1 / math.sqrt(width) if kind == "gru" else math.sqrt(6 / (fan + width))
        bias = .01 if kind in ("conv", "dense") else 0
        result[key] = [(2 * next(rnd) - 1) * bound for _ in range(n)] + [bias] * (counts[key] - n)
        channels = width or channels
    return result


def _metrics(pred, source):
    _vector(pred, 24)
    target = source == "target"
    rnd = _stream(917 if target else 531)
    a, b = (.91, 1.47) if target else (.35, .28)
    truth = [(0.24 if target else 0) + (.78 if target else .85) *
             math.sin(2 * math.pi * i / (27 if target else 25) + a)
             + .2 * math.sin(2 * math.pi * i / (12 if target else 10) + b) + .04 * (next(rnd) - .5)
             for i in range(24 + (32 if target else 96) + 24)][-24:]
    errors = [p - y for p, y in zip(pred, truth)]
    sse = sum(e * e for e in errors)
    avg = sum(truth) / len(truth)
    return dict(rmse=math.sqrt(sse / 24), mae=sum(map(abs, errors)) / 24,
                r2=1 - sse / sum((y - avg) ** 2 for y in truth))


def evaluate(snap, output):
    """Check worker output and calculate the displayed scores against fixed targets.

    This adapter validates the local browser's output. It does not attest that a
    third-party client trained the network or replay the optimiser on the server.
    """
    snapshot(snap)
    _check(snap["canvas"] == "network" and snap["tab"] == "results")
    recipe, start = snap["plan"]["recipe"], snap["plan"]["start"]
    counts = _recipe(recipe, training=True)
    _shape(output, {"initial", "stages"})
    stages = output["stages"]
    _check(type(stages) is list and len(stages) == len(recipe["stages"]))
    files, keys, records = {}, [], []
    total = sum(counts.values())

    # Attachments contain each checkpoint once. The light tree holds only
    # fingerprints and aggregate metrics, never the actual weights.
    def archive(weights):
        _weights(weights, counts)
        key = _fingerprint(recipe, weights)
        filename = key + ".json"
        if filename not in files:
            body = json.dumps(weights, separators=(",", ":"), allow_nan=False).encode("ascii")
            files[filename] = base64.b64encode(body).decode("ascii")
            keys.append(key)
        return key

    initial = output["initial"]
    if start:
        _check(archive(initial) == start["fingerprint"], "起始权重与所选记录不匹配。")
    else:
        _check(initial is None)
    previous = initial or _initial(recipe, counts)
    for plan, row in zip(recipe["stages"], stages):
        _shape(row, {"before", "train", "val", "pred", "checkpoint"})
        _vector(row["train"], plan["epochs"])
        _vector(row["val"], plan["epochs"])
        _check(_number(row["before"]) and min(row["train"] + row["val"] + [row["before"]]) >= 0)
        metrics = _metrics(row["pred"], plan["source"])
        _check(math.isclose(metrics["rmse"], row["val"][-1], rel_tol=1e-9, abs_tol=1e-10),
               "阶段验证误差与本机模拟序列不匹配。")
        checkpoint = row["checkpoint"]
        key = archive(checkpoint)
        changed = [k for k in counts if checkpoint[k] != previous[k]]
        _check(set(changed).issubset(plan["train"]), "冻结积木的权重发生变化。")
        records.append(dict(source=plan["source"], epochs=plan["epochs"], lr=plan["lr"],
                            before=row["before"], train=row["train"], val=row["val"], after=row["val"][-1],
                            fingerprint=key, changed=changed, total=total,
                            trainable=sum(counts[k] for k in plan["train"]),
                            nTrain=32 if plan["source"] == "target" else 96, nVal=24))
        previous = checkpoint
    last = records[-1]
    model = " → ".join(_NAMES[b["kind"]] for b in recipe["blocks"][:-1])
    dataset = "模拟序列 · " + ("目标域" if last["source"] == "target" else "源域")
    code = sha256(_WORKER.read_bytes()).hexdigest()
    meta = dict(canvas="network", modelLabel=model, dataset=dataset,
                protocol="时序留出 · 24 步预测下一点", unit="", source=last["source"],
                samples=last["nTrain"] + last["nVal"], nTrain=last["nTrain"], nVal=last["nVal"],
                code_sha256=code, compareKey=f"network:{code}:{last['source']}", seed=recipe["seed"],
                stages=len(stages), parameters=total, trainable=last["trainable"], warm=start is not None,
                epochs=sum(s["epochs"] for s in records), weightKeys=keys)
    summary = [dict(model=snap["model"], variant=snap["variant"], label=f"第 {len(stages)} 阶段",
                    n_features=1, **metrics)]
    title = recipe["name"] if recipe["name"] != "时序迁移实验" else model + " · " + str(len(stages)) + " 阶段"
    return title, dict(meta=meta, summary=summary, files=files, stages=records)
