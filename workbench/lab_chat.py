"""Scoped research conversations. No tool calls, uploads or cross-branch retrieval."""
from __future__ import annotations

import http.client
import json
from typing import Callable

MODEL_NAMES = {"ridge": "岭回归", "gbr": "梯度提升树", "rf": "随机森林"}
SYSTEM = ("你是 ML Bench 实验助手。只回答用户的问题，不执行操作。请用简体中文，优先引用当前节点给出的数字。"
          "未提供的指标不要猜测。明确区分模拟训练、预计算回放、单模型设计和自有表格。不同数据或验证划分的结果不可直接排名。")
MAX_TURNS = 12


def nearest_run(path, snapshot):
    """A newly edited plan cannot inherit metrics from another configuration."""
    for node in reversed(path):
        if node["hasResult"]:
            saved = node["snapshot"]
            if saved.get("canvas") != snapshot.get("canvas") or saved["source"] != snapshot["source"]:
                break
            if snapshot.get("canvas") and (saved["model"], saved["variant"]) != (snapshot["model"], snapshot["variant"]):
                break
            def settings(s):
                # Browsing another column doesn't change a quick validation, but
                # changing its model, file, feature set or validation scheme does.
                if s.get("canvas") == "quick":
                    return {k: v for k, v in s["plan"].items() if k not in ("x", "y", "focus", "method")}
                return s["plan"]
            if settings(saved) == settings(snapshot):
                return node
            break
    return None


def selected(run, snapshot):
    if not run:
        return None
    return next((r for r in run["summary"] if r["model"] == snapshot["model"]
                 and r["variant"] == snapshot["variant"]), None)


def canvas_brief(snapshot, run):
    """Only built-in identifiers, counts and aggregate metrics enter a shared brief."""
    kind, plan = snapshot["canvas"], snapshot["plan"]
    if kind == "architecture":
        cfg = plan["config"]
        return (f"单模型设计 · {cfg['model']} · {cfg['task']} · 输入维度 {cfg['input_dim']} · "
                f"深度 {cfg['depth']} · 宽度 {cfg['width']} · 种子 {cfg['seed']} · 未运行新实验")
    bits = []
    if kind == "network":
        recipe = plan["recipe"]
        bits = ["积木组合", " → ".join(b["kind"] for b in recipe["blocks"]),
                "已有权重" if plan["start"] else "随机初始化", f"种子 {recipe['seed']}"]
        for idx, stage in enumerate(recipe["stages"], 1):
            source = "源" if stage["source"] == "pre" else "目标"
            bits.append(f"阶段 {idx} · {source}序列 {stage['epochs']} 轮，学习率 {stage['lr']}，"
                        f"训练 {len(stage['train'])} 块")
    elif kind == "quick":
        bits = ["快速验证", "本地表格" if snapshot["source"] == "import" else "模拟训练集",
                snapshot["model"], f"{len(plan['chosen'])} 列特征",
                "留一法" if plan["cv"] == "loo" else f"{plan['cv']} 折",
                "按组验证" if plan["group"] >= 0 else "逐行验证"]
    elif kind == "regression":
        bits = ["回归试跑 · 预计算", snapshot["model"], plan["profile"],
                "折外验证" if snapshot["variant"] == "oof" else "开发验证"]
    row = selected(run, snapshot)
    if row:
        meta = run["meta"]
        u = " " + meta["unit"] if meta["unit"] else ""
        bits += [meta["modelLabel"], meta["dataset"], meta["protocol"]]
        if kind == "network":
            bits.append(f"末阶段可训练参数 {meta['trainable']}/{meta['parameters']}")
        for metric, name in (("rmse", "RMSE"), ("mae", "MAE"), ("r2", "R²")):
            if row.get(metric) is not None:
                bits.append(f"{name} {row[metric]:.4f}" + ("" if metric == "r2" else u))
    else:
        bits.append("尚无匹配的运行结果")
    return " · ".join(bits)


def brief(snapshot, run):
    if "canvas" in snapshot:
        return canvas_brief(snapshot, run)
    p = snapshot["plan"]
    bits = ["Tg 回归", "模拟数据" if snapshot["source"] == "demo" else "论文补充表",
            f"按配方分组 {p['folds']} 折",
            f"{len(p['split_seeds'])} 个划分种子", f"{len(p['model_seeds'])} 个模型种子（树模型）"]
    row = selected(run, snapshot)
    if row:
        bits += [MODEL_NAMES[row["model"]], f"{row['n_features']} 列（{row['variant']}）",
                 f"RMSE {row['rmse']:.2f} K", f"R² {row['r2']:.3f}", f"MAE {row['mae']:.2f} K"]
        if row["variant"] != row["reference"]:
            bits += [f"比 {row['reference']} 改善 {row['improved_splits']}/{row['splits']} 次"]
    else:
        bits += ["待运行", "、".join(MODEL_NAMES[k] for k in p["models"]),
                 f"描述符数量 {p['k']}" if p["k"] else "未扫描特征数量"]
    return " · ".join(bits)


def messages(path, question, context):
    # Adapted from TreeAI ChatFlow's parent-chain construction (MIT, see docs/licenses).
    # Only paired chat turns on the selected path count. Notes and siblings never travel.
    turns = [n for n in path if n["kind"] == "chat"][-MAX_TURNS:]
    items = [{"role": "system", "content": SYSTEM}]
    for node in turns:
        items.append({"role": "user", "content": node["question"]})
        items.append({"role": "assistant", "content": node["answer"]})
    items.append({"role": "user", "content": (context + "\n" if context else "") + question})
    return items


def deepseek(key: str, model: str) -> Callable:
    """Use one fixed HTTPS destination. Keep keys and provider errors out of the UI."""
    def complete(items):
        client = http.client.HTTPSConnection("api.deepseek.com", timeout=90)
        try:
            payload = json.dumps({"model": model, "messages": items, "stream": False,
                                  "max_tokens": 1600, "thinking": {"type": "disabled"}}).encode()
            client.request("POST", "/chat/completions", payload,
                           {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            response = client.getresponse()
            if response.status != 200:
                raise ValueError(f"DeepSeek 返回 HTTP {response.status}，未保存本次问答。")
            text = json.loads(response.read(512 * 1024))["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("模型未返回文本，未保存本次问答。")
            return text.strip()
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, IndexError) as exc:
            raise ValueError("DeepSeek 请求失败，原问题已保留，请检查连接与配置。") from exc
        finally:
            client.close()
    return complete


def local_reply(question, snapshot, run):
    """An explicitly labelled, deterministic aid for people without an API key."""
    p = snapshot["plan"]
    if "canvas" in snapshot:
        kind = snapshot["canvas"]
        if "对照" in question:
            tip = "从同一节点新建两个分支，固定数据、验证范围和随机种子。每次只改一个因素，运行后在「横向对比」核对。"
        elif kind == "network":
            tip = ("在各训练阶段核对「冻结」与「训练」，在训练结果中检查可训练参数个数。"
                   "只比较相同验证序列的误差，源序列和目标序列应分开解读。")
        elif kind == "architecture":
            tip = ("检查输入通道、输出维度与任务类型是否一致。试算记录是固定示例。"
                   "可在积木组合页训练支持的网络，或导出 Python 模板接入本机数据。")
        elif kind == "quick":
            tip = ("同一对象的重复测量请按组划分。排除编号、目标派生值和预测时不可得的特征。"
                   "用相同分组和折数对比模型。")
        else:
            tip = ("回归画布复用预计算数据。固定划分与评估范围后，每次更换一项预处理或模型。"
                   "请勿将折外误差与开发验证误差直接相减。")
        return canvas_brief(snapshot, run) + "\n\n" + tip
    row = selected(run, snapshot)
    if any(word in question for word in ("划分", "泄漏", "分组", "重复")):
        return (f"这份计划按基础输入分组，使用 {p['folds']} 折和 {len(p['split_seeds'])} 次划分。"
                "同一配方的重复测量要放在同一折，描述符排序只在训练折内拟合。\n\n"
                "建议再核对两件事：同一批次是否跨组，预测时能否提前知道测试方式。")
    if any(word in question for word in ("特征", "消融", "列", "方案", "对照")):
        tip = "固定模型和划分种子，在「特征消融」里调整 k。看同折误差的变化，再用独立测试集确认。"
        if row:
            choices = sorted((r for r in run["summary"] if r["model"] == row["model"] and
                              (r["variant"].startswith("K") or r["variant"] == "M2")), key=lambda r:r["n_features"])
            if len(choices) > 1:
                return ("本次扫描的 RMSE\n" + "\n".join(f"{r['n_features']} 列   {r['rmse']:.2f} K" for r in choices)
                        + "\n\n" + tip)
        return tip
    if any(word in question for word in ("结果", "指标", "误差", "稳定", "种子", "解读", "RMSE")):
        if row:
            sd = row.get("rmse_sd")
            spread = f"划分间标准差为 {sd:.2f} K。" if sd is not None else "仅一次划分，无法估计划分间标准差。"
            return (f"{MODEL_NAMES[row['model']]}使用 {row['n_features']} 列，折外 RMSE 为 {row['rmse']:.2f} K，"
                    f"MAE 为 {row['mae']:.2f} K。{spread}\n\n在「同折对照」检查每次划分。"
                    "若要评价新配方，另留独立测试集。")
        return "当前计划还没有匹配的结果。先运行实验，再打开「实验结果」选择一个模型和方案。"
    return "本地助手只按已运行的指标和固定规则解释划分、消融与误差。开放式提问请在启动时启用 DeepSeek。"
