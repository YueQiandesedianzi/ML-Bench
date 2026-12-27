"""Portable, aggregate-only outputs for verified ML Bench Tg trials."""
from __future__ import annotations

import csv
from html import escape
from io import StringIO
from statistics import fmean, stdev

MODELS = {"ridge": ("岭回归", "#3160b5"), "gbr": ("梯度提升树", "#00765f"), "rf": ("随机森林", "#b2491c")}
SOURCES = {"synthetic": "虚构数据演示", "jin_encoded_121": "Lu Jin 等 · 论文补充表重跑"}
LABELS = {"M1": "结构、配方", "M1-Test": "M1 加测试方式", "M1-Process": "M1 加工艺",
          "M2": "全部输入", "M2+cross": "M2 加 CHS × R"}
METRICS = ("rmse", "mae", "r2", "high")


def _label(variant, columns):
    if variant.startswith("D"):
        return "去掉 " + columns[int(variant[1:])]
    if variant.startswith("K"):
        return f"固定 14 列 + {int(variant[1:])} 个描述符"
    return LABELS[variant]


def _avg(values):
    return None if None in values else fmean(values)


def _sd(values):
    return None if len(values) < 2 or None in values else stdev(values)


def tables(result):
    """Pair the exact same seeds, average within splits, then give each split one vote."""
    plan, meta = result["plan"], result["meta"]
    lookup = {(s["model"], s["variant"], s["split"], s["seed"]): s for s in result["scores"]}
    if len(lookup) != len(result["scores"]):
        raise ValueError("模型、特征、划分与种子组合重复")
    summary, paired = [], []
    for model in plan["models"]:
        seeds = [None] if model == "ridge" else plan["model_seeds"]
        for variant in meta["variants"]:
            ref = "M1" if variant in ("M1-Test", "M1-Process") and "M1" in meta["variants"] else "M2"
            keys = dict(source=meta["source"], model=model, variant=variant)
            comparisons = []
            for split in plan["split_seeds"]:
                trial = [lookup[model, variant, split, seed] for seed in seeds]
                baseline = [lookup[model, ref, split, seed] for seed in seeds]
                pair = dict(keys, split_seed=split, reference=ref)
                for metric in METRICS:
                    a = pair[metric] = _avg([v[metric] for v in trial])
                    b = pair["ref_" + metric] = _avg([v[metric] for v in baseline])
                    pair["delta_" + metric] = None if a is None or b is None else a - b
                comparisons.append(pair)
            row = dict(keys, label=_label(variant, meta["columns"]), n_features=trial[0]["n_features"],
                       splits=len(comparisons), seeds_per_split=len(seeds), reference=ref)
            for metric in (*METRICS, "delta_rmse"):
                values = [p[metric] for p in comparisons]
                row[metric], row[metric + "_sd"] = _avg(values), _sd(values)
            row["improved_splits"] = sum(p["delta_rmse"] < 0 for p in comparisons)
            summary.append(row)
            paired.extend(comparisons)
    return summary, paired


def _csv(rows):
    buf = StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def _plot(summary, source):
    models = list(dict.fromkeys(r["model"] for r in summary))
    by_key = {(r["model"], r["variant"]): r for r in summary}
    variants = [r["variant"] for r in summary if r["model"] == models[0]]
    ks = sorted(int(k[1:]) for k in variants if k.startswith("K") and k != "K19")
    if ks:
        # M2 is also the full 19-descriptor endpoint, even if K19 was not requested.
        keys = [f"K{k}" for k in ks] + ["M2"]
        labels = [str(14 + k) for k in ks + [19]]
        positions = [int(v) for v in labels]
        axis = "输入列数  /  固定 14 列 + 训练折内排名前 k 的结构描述符"
    else:
        keys = [v for v in variants if v in LABELS]
        labels, positions = keys, list(range(len(keys)))
        axis = "输入方案  /  M2 为全量参照，单列删除见明细表"
    data = [by_key[m, k] for m in models for k in keys]
    low = min(r["rmse"] - (r["rmse_sd"] or 0) for r in data)
    high = max(r["rmse"] + (r["rmse_sd"] or 0) for r in data)
    pad = max((high - low) * 0.1, 0.05)
    lo, hi = low - pad, high + pad

    def y(val):
        return 361 - (val - lo) * 265 / (hi - lo)

    def x(pos):
        return 505 if len(keys) == 1 else 116 + 782 * (pos - positions[0]) / (positions[-1] - positions[0])

    lines = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 466" role="img" '
             'aria-labelledby="plot-title plot-desc">', '<title id="plot-title">Tg 折外预测 RMSE</title>',
             f'<desc id="plot-desc">{axis}。误差条为划分间的样本标准差。</desc>',
             '<rect width="960" height="466" fill="white"/>',
             '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="16" fill="#173339">',
             f'<text x="30" y="33" font-size="19" font-weight="bold">{source}</text>',
             '<text x="30" y="73">折外 RMSE / K ↓</text>']
    for i in range(6):
        tick = lo + i * (hi - lo) / 5
        py = y(tick)
        lines.append(f'<path d="M85 {py:.2f}H930" stroke="#dce6e4"/>'
                     f'<text text-anchor="end" x="76" y="{py+5:.2f}">{tick:.2f}</text>')
    for pos, label in zip(positions, labels):
        lines.append(f'<text x="{x(pos):.2f}" y="389" text-anchor="middle">{label}</text>')
    for i, model in enumerate(models):
        name, color = MODELS[model]
        lx = 509 + 145 * i
        lines.append(f'<path d="M{lx} 28h26" stroke="{color}" stroke-width="4"/>'
                     f'<text x="{lx+34}" y="34">{name}</text>')
        # Dodge only the error bars so coincident data remain readable at the true x value.
        offset = (i - (len(models) - 1) / 2) * 10
        dots = []
        for pos, key in zip(positions, keys):
            row = by_key[model, key]
            value, sd = row["rmse"], row["rmse_sd"]
            px, py = x(pos), y(value)
            dots.append(f"{px:.2f},{py:.2f}")
            if sd is not None:
                bx, top, bottom = px + offset, y(value + sd), y(value - sd)
                lines.append(f'<path stroke="{color}" stroke-width="1.5" fill="none" '
                             f'd="M{px:.2f} {py:.2f}h{offset} M{bx:.2f} {top:.2f}V{bottom:.2f} '
                             f'M{bx-4:.2f} {top:.2f}h8 M{bx-4:.2f} {bottom:.2f}h8"/>')
            lines.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="4.8" fill="{color}" stroke="white">'
                         f'<title>{name} · {key} · {value:.3f} K</title></circle>')
        if ks:
            lines.append(f'<polyline points="{" ".join(dots)}" fill="none" stroke="{color}" stroke-width="2"/>')
    note = "误差条为划分间 ±1 个样本标准差，不代表置信区间" if data[0]["splits"] > 1 else "仅一次划分，未估计划分间标准差"
    lines.append(f'<text x="505" y="420" text-anchor="middle">{axis}</text>'
                 f'<text x="505" y="449" text-anchor="middle" font-size="14" fill="#516768">{note}</text></g></svg>')
    return "\n".join(lines)


def _html(result, rows, svg, source):
    plan, meta = result["plan"], result["meta"]
    parts = []
    for row in rows:
        def score(metric):
            mean, sd = row[metric], row[metric + "_sd"]
            if mean is None:
                return "—"
            digits = 3 if metric == "r2" else 2
            return f"{mean:.{digits}f}" + ("" if sd is None else f" ± {sd:.{digits}f}")

        wins = "—" if row["variant"] == row["reference"] else f'{row["improved_splits"]}/{row["splits"]}'
        cells = [MODELS[row["model"]][0], row["variant"] + " · " + row["label"], row["n_features"],
                 *(score(k) for k in METRICS), row["reference"], f'{row["delta_rmse"]:+.3f}', wins]
        parts.append("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in cells) + "</tr>")
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tg 特征消融 · {source}</title>
<style>body{{max-width:1180px;margin:auto;padding:3%;color:#143637;font:16px/1.65 system-ui,sans-serif}}
svg{{display:block;margin:auto;width:100%;max-width:960px;min-width:720px}}div{{overflow:auto}}
table{{font-size:14px;white-space:nowrap;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{padding:10px 8px;text-align:right;border-bottom:1px solid #dce6e4}}
th,td:nth-child(4){{background:#ecf6f3;color:#006650}}td:nth-child(-n+2){{text-align:left}}
@media print{{body{{padding:0}}table{{font-size:9px}}td,th{{padding:4px}}svg{{min-width:0}}div{{overflow:visible}}}}</style>
<h1>Tg 特征消融 · {source}</h1>
<p>{meta['samples']} 条记录 · {meta['groups']} 组基础输入 · {len(plan['split_seeds'])} 次分组划分 × {plan['folds']} 折 · {meta['fits']} 次拟合</p>
<div>{svg}</div><h2>同折对照</h2>
<p>先合并各折的留出预测计算指标，再对同一划分的模型种子取均值，最后报告跨划分均值与样本标准差。
ΔRMSE 为当前方案减去参照，负值表示改善。高温区为 Tg &gt; 273.15 K，共 {meta['high_Tg']} 条。误差单位为 K。</p>
<div><table><thead><tr><th>模型</th><th>输入</th><th>列数</th><th>RMSE ↓</th><th>MAE ↓</th><th>R² ↑</th>
<th>高温 RMSE ↓</th><th>参照</th><th>ΔRMSE</th><th>改善次数</th></tr></thead><tbody>{''.join(parts)}</tbody></table></div>
<p>划分种子 {', '.join(map(str, plan['split_seeds']))}。随机模型种子 {', '.join(map(str, plan['model_seeds']))}。岭回归每折只训练一次。</p>
<p>本报告用于探索。按基础输入分组无法保证文献或材料家族独立。若据此选择模型或列数，应另做嵌套验证或独立测试。</p></html>"""


def files(result) -> dict[str, bytes]:
    """Render only aggregate scores. Do not copy OOF rows, paths or input files into the report."""
    summary, paired = tables(result)
    source = SOURCES[result["meta"]["source"]]
    svg = _plot(summary, source)
    return {"summary.csv": _csv(summary), "paired.csv": _csv(paired), "ablation.svg": svg.encode(),
            "report.html": _html(result, summary, svg, source).encode()}
