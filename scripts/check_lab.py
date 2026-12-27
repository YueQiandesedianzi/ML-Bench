"""Exercise the local experiment tree with three small synthetic Tg runs.

Install requirements-tg.txt and playwright. Install Chromium with
`python -m playwright install chromium` or set CHROME_PATH. Run
`python scripts/check_lab.py` from the repository root. No existing workspace,
running server or AI key is used.
"""
from base64 import b64decode
import csv
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import tg_study
from workbench.lab import Lab, make_server


def check_split(page):
    grip = page.locator("#grip")
    expect(grip).to_have_attribute("aria-valuenow", "35")
    assert abs(page.locator("#left").bounding_box()["width"] / page.viewport_size["width"] - .35) < .001
    box = grip.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 140, y, steps=6)
    page.mouse.up()
    assert int(grip.get_attribute("aria-valuenow")) > 35
    grip.dblclick()
    expect(grip).to_have_attribute("aria-valuenow", "35")
    page.locator("#collapse").click()
    expect(page.locator("#left")).to_be_hidden()
    page.locator("#expand").click()
    expect(page.locator("#left")).to_be_visible()


def check_count(page, total):
    expect(page.locator("#count")).to_have_text(str(total))
    expect(page.locator(".treeItem .open:has(.marker.run)")).to_have_count(total)


def fork(page, title, total):
    page.locator("#fork").click()
    page.locator("#dBody input").fill(title)
    page.locator("#confirm").click()
    expect(page.locator(".draftRow[data-node]").filter(has_text=title)).to_be_visible()
    expect(page.locator("#send")).to_be_enabled()
    check_count(page, total)


def message(page, text, total, note=False):
    if note:
        page.locator("#mode").click()
    page.locator("#question").fill(text)
    page.locator("#send").click()
    expect(page.locator("#thread")).to_contain_text(text)
    expect(page.locator("#send")).to_be_enabled()
    check_count(page, total)
    if note:
        expect(page.locator("#thread .note").last).to_have_text(text)
        page.locator("#mode").click()
    else:
        expect(page.locator("#thread .answer").last).to_be_visible()


def is_run(request):
    return request.url.endswith("/api/lab") and request.post_data_json["op"] == "run"


def run(page, plan, total):
    canvas = page.frame_locator("#canvas")
    canvas.locator("#tgPlanFile").set_input_files({
        "name": "plan.json", "mimeType": "application/json", "buffer": json.dumps(plan).encode()
    })
    expect(canvas.locator("#tgSource")).to_have_value("demo")
    with page.expect_response(lambda r: is_run(r.request), timeout=120_000) as pending:
        canvas.locator("[data-a=tgRun]").click()
    response = pending.value
    assert response.ok, response.text()
    assert response.request.post_data_json["payload"] == {"source": "demo", "plan": plan}
    record = response.json()
    result = record["result"]
    assert result["meta"]["source"] == "synthetic"
    assert result["meta"]["fits"] == tg_study.estimate(plan)
    expect(canvas.locator("#tgResults")).to_be_visible()
    check_count(page, total)
    expect(page.locator("#send")).to_be_enabled()
    return record


def score(record, model, variant="M2"):
    row = next(r for r in record["result"]["summary"] if r["model"] == model and r["variant"] == variant)
    return f'{row["rmse"]:.2f}'


def open_run(page, record):
    page.locator(f'.treeItem .open[data-node="{record["id"]}"]').click()
    expect(page.locator("#send")).to_be_enabled()
    expect(page.frame_locator("#canvas").locator("#tgResults")).to_be_visible()


def check_comparison(page, baseline, a, b):
    page.locator("[data-view=map]").click()
    expect(page.locator("#graph [data-pick]")).to_have_count(3)
    expect(page.locator("#graph .nodeBox")).to_have_count(4)  # Start and three runs only.
    for record in (baseline, a, b):
        page.locator(f'[data-pick="{record["id"]}"]').check()
    page.locator("#toCompare").click()
    scores = page.locator(".lc-score td")
    expect(scores).to_have_text([score(baseline, "ridge"), score(a, "gbr"), score(b, "ridge")])
    expect(page.locator(".lc-delta td").last).to_contain_text("划分种子不同")
    second = page.locator(".lc-area thead th").nth(2)
    second.locator("select").first.select_option("ridge")
    second.locator("select").last.select_option("K3")
    expect(scores.nth(1)).to_have_text(score(a, "ridge", "K3"))
    second.locator(".lc-meta button").click()
    expect(second).to_have_class("lc-base")
    with page.expect_download() as event:
        page.locator("#csv").click()
    with event.value.path().open(encoding="utf-8-sig", newline="") as stream:
        rows = {label: cells for label, *cells in csv.reader(stream)}
    assert rows["特征方案"][1].startswith("K3 ")
    assert rows["Δ RMSE / K"][0] and rows["Δ RMSE / K"][1:] == ["", ""]
    page.locator(".lc-title").last.click()
    expect(page.frame_locator("#canvas").locator(".tgMetrics b").first).to_have_text(score(b, "ridge"))


def check_tree(page, url):
    runs = []
    page.on("request", lambda r: runs.append(r) if is_run(r) else None)
    page.goto(url)
    expect(page.locator("#fork")).to_be_enabled()
    check_count(page, 0)
    check_split(page)
    plan = dict(tg_study.default_plan(), models=["ridge"], groups=["M2"], k=[],
                split_seeds=[11], model_seeds=[7], folds=3, interaction=False)
    baseline = run(page, plan, 1)
    q_a, q_b = "方案甲如何比较特征数量？", "方案乙如何避免分组泄漏？"
    note = "仅在方案甲保留的观察"
    fork(page, "方案甲", 1)
    message(page, q_a, 1)
    message(page, note, 1, note=True)
    a = run(page, dict(plan, models=["ridge", "gbr"], k=[3]), 2)

    open_run(page, baseline)
    fork(page, "方案乙", 2)
    thread = page.locator("#thread")
    expect(thread).not_to_contain_text(q_a)
    expect(thread).not_to_contain_text(note)
    message(page, q_b, 2)
    b = run(page, dict(plan, split_seeds=[29]), 3)
    message(page, "乙组复核划分种子", 3, note=True)
    expect(page.locator(".draftRow")).to_have_count(0)
    open_run(page, a)
    expect(thread).to_contain_text(q_a)
    expect(thread).to_contain_text(note)
    expect(thread).not_to_contain_text(q_b)
    check_comparison(page, baseline, a, b)
    expect(thread).to_contain_text(q_b)
    expect(thread).not_to_contain_text(q_a)

    # Removing one terminal run must preserve the other branch across reloads.
    page.locator(f'[data-delete="{b["id"]}"]').click()
    expect(page.locator("#dBody .impact b")).to_have_text(["1 次实验", "1 轮对话", "1 条笔记", "4 个文件"])
    page.locator("#confirm").click()
    check_count(page, 2)
    expect(page.locator("#send")).to_be_enabled()
    page.reload()
    expect(page.locator("#fork")).to_be_enabled()
    check_count(page, 2)
    expect(page.locator(".draftRow")).to_have_count(0)
    expect(page.locator(f'[data-node="{b["id"]}"]')).to_have_count(0)
    open_run(page, a)
    expect(thread).to_contain_text(q_a)
    expect(thread).not_to_contain_text(q_b)
    canvas = page.frame_locator("#canvas")
    expect(canvas.locator(".tgMetrics b").first).to_have_text(score(a, "gbr"))
    with page.expect_download() as event:
        canvas.locator('[data-a=tgDownload][data-v="summary.csv"]').click()
    assert event.value.path().read_bytes() == b64decode(a["result"]["files"]["summary.csv"])
    assert len(runs) == 3, "Restoring an experiment must not trigger another training request."
    return a


def check_phone(phone, url, a):
    phone.goto(url)
    expect(phone.locator("#fork")).to_be_enabled()
    phone.locator("#expand").tap()
    check_count(phone, 2)
    phone.locator(f'.treeItem .open[data-node="{a["id"]}"]').tap()
    expect(phone.frame_locator("#canvas").locator(".tgMetrics b").first).to_have_text(score(a, "gbr"))
    phone.locator("[data-view=compare]").tap()
    expect(phone.locator(".lc-score td")).to_have_count(2)
    assert phone.locator(".lc-area").evaluate("el => el.scrollWidth > el.clientWidth")
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")


def main():
    errors = []
    with TemporaryDirectory() as directory, make_server(Lab(directory), port=0) as http, sync_playwright() as pw:
        url = f"http://127.0.0.1:{http.server_port}/lab"
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            desktop = browser.new_page(viewport={"width": 1530, "height": 980})
            desktop.on("pageerror", lambda e: errors.append(str(e)))
            a = check_tree(desktop, url)
            phone = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
            phone.on("pageerror", lambda e: errors.append(str(e)))
            check_phone(phone, url, a)
            browser.close()
            assert not errors, errors
            print("Lab split, drafts, messages, three runs, comparison, deletion, restore and mobile passed.")
        finally:
            http.shutdown()
            thread.join(timeout=2)


if __name__ == "__main__":
    main()
