"""Scoped research conversations. No tool calls, uploads or cross-branch retrieval."""
from __future__ import annotations

import http.client
import json
from typing import Callable

MODEL_NAMES = {"ridge": "岭回归", "gbr": "梯度提升树", "rf": "随机森林"}
SYSTEM = ("你是 ML Bench 实验助手。只回答用户的问题，不执行操作。请用简体中文，优先引用当前节点给出的数字。"
          "未提供的指标不要猜测。区分虚构数据和论文复现，区分探索性比较与独立测试。")
MAX_TURNS = 12


def nearest_run(path, snapshot):
    """A newly edited plan cannot inherit metrics from another configuration."""
    for node in reversed(path):
        if node["hasResult"]:
            saved = node["snapshot"]
            if saved["plan"] == snapshot["plan"] and saved["source"] == snapshot["source"]:
                return node
            break
    return None


def selected(run, snapshot):
    if not run:
        return None
    return next((r for r in run["summary"] if r["model"] == snapshot["model"]
                 and r["variant"] == snapshot["variant"]), None)


def brief(snapshot, run):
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
