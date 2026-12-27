"""Exercise V5 with the real local Tg backend and synthetic data only.

Optional UI check, run from the repository root after installing
requirements-tg.txt and playwright. Install the browser with
`python -m playwright install chromium` or point CHROME_PATH at Chromium.
Run with `python scripts/check_tg_canvas.py`. No running server is needed.
"""
from base64 import b64decode
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frontend import server
from workbench import tg_http, tg_study


def download(page, selector):
    with page.expect_download() as event:
        page.locator(selector).click()
    return event.value.path().read_bytes()


def check_plot(page, plan, result):
    # Both SVGs are in the DOM. Only the plot fitting the current viewport
    # should participate in interaction. K19 shares its point with M2.
    visible_plot = page.locator("#tgPlot svg:visible")
    points = len(plan["models"]) * len(plan["k"])
    expect(page.locator("#tgVariant")).to_have_value("M2")
    expect(visible_plot).to_have_count(1)
    expect(visible_plot.locator("[data-a=tgPoint]")).to_have_count(points)
    visible_plot.locator('[data-a=tgPoint][data-v="ridge|K3"]').click()
    expect(page.locator("#tgModel")).to_have_value("ridge")
    expect(page.locator("#tgVariant")).to_have_value("K3")
    row = next(r for r in result["summary"] if r["model"] == "ridge" and r["variant"] == "K3")
    expect(page.locator(".tgMetrics b").first).to_have_text(f'{row["rmse"]:.2f}')
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".tgCompact svg")).to_be_visible()
    expect(visible_plot).to_have_count(1)
    expect(visible_plot.locator("[data-a=tgPoint]")).to_have_count(points)
    expect(page.locator("#tgVariant")).to_have_value("K3")
    page.locator('[data-a=tgChart][data-v="groups"]').click()
    drop_point = visible_plot.locator('[data-a=tgPoint][data-v="ridge|D0"]')
    drop_point.press("Enter")
    expect(drop_point).to_be_focused()
    expect(page.locator("#tgVariant")).to_have_value("D0")
    page.set_viewport_size({"width": 1530, "height": 980})


def check_recovery(page, plan, result):
    results = page.locator("#views [data-a=tgTab][data-v=results]")
    undo = page.locator("[data-a=tgUndo]")
    page.locator("#tgSplitSeeds").fill("42")
    expect(results).to_be_disabled()
    undo.click()
    expect(results).to_be_enabled()
    assert json.loads(download(page, "[data-a=tgSave]")) == plan

    # Undo should revert the source, not the fold-count edit that preceded it.
    page.locator("[data-tg-node=source]").click()
    page.locator("#tgFolds").select_option("5")
    page.locator("#tgSource").select_option("paper")
    undo.click()
    expect(page.locator("#tgSource")).to_have_value("demo")
    expect(page.locator("#tgFolds")).to_have_value("5")
    expect(results).to_be_disabled()

    # The completed run can be opened from a different draft without refitting.
    page.locator("[data-a=tgHistory]").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    dialog.locator('[data-a=tgRestore][data-v="1"]').click()
    expect(dialog).not_to_be_visible()
    expect(page.locator("#tgResults")).to_be_visible()
    assert json.loads(download(page, "[data-a=tgSave]")) == plan
    restored = download(page, '[data-a=tgDownload][data-v="summary.csv"]')
    assert restored == b64decode(result["files"]["summary.csv"])


def check_canvas(page, url):
    page.goto(url)
    page.locator("#p5width").select_option("16")
    page.locator("#nav [data-a=tgOpen]").click()
    expect(page.locator("#tgBoard")).to_be_visible()
    assert len(page.context.pages) == 1

    # Offline metadata must match the backend, including the column indices.
    page.locator("#tgPreset").select_option("full")
    assert json.loads(download(page, "[data-a=tgSave]")) == tg_study.default_plan()
    assert page.locator(".tgColumns label").all_text_contents() == tg_study.COLUMNS
    page.locator("#tgPreset").select_option("fast")
    # Removing and reattaching the block must preserve asymmetric edits.
    page.locator("[data-tg-node=seeds]").click()
    page.locator("#tgModelSeeds").fill("103")
    page.locator("[data-a=tgRemove][data-v=seeds]").click()
    page.locator("#blocks .brick[data-v=tg-seeds]").click()
    expect(page.locator("#tgModelSeeds")).to_have_value("103")
    page.locator("#tgPreset").select_option("fast")

    # Remove every optional block and verify the plan, not just the DOM.
    blocks = ("features", "ablation", "seeds")
    for block in blocks:
        page.locator(f"[data-tg-node={block}]").click()
        page.locator(f"[data-a=tgRemove][data-v={block}]").click()
        expect(page.locator(f"#blocks .brick[data-v=tg-{block}]")).to_have_attribute("aria-pressed", "false")
    baseline = json.loads(download(page, "[data-a=tgSave]"))
    tg_study.validate(baseline)
    assert baseline["groups"] == ["M2"] and not baseline["k"]
    assert not baseline["interaction"] and not baseline.get("drop")
    assert len(baseline["split_seeds"]) == len(baseline["model_seeds"]) == 1

    for block in blocks:
        brick = page.locator(f"#blocks .brick[data-v=tg-{block}]")
        brick.drag_to(page.locator("#tgBoard"))
        expect(brick).to_have_attribute("aria-pressed", "true")
    page.locator("[data-tg-node=seeds]").click()
    seeds = page.locator("#tgSplitSeeds")
    run = page.locator("[data-a=tgRun]")
    seeds.fill("11, 11")
    expect(run).to_be_disabled()
    expect(page.locator("[data-a=tgRemove][data-v=seeds]")).to_be_disabled()
    expect(page.locator("#tgError")).to_be_visible()
    seeds.fill("11，37")
    page.locator("#tgModelSeeds").fill("7, 19")
    page.locator("[data-tg-node=ablation]").click()
    page.locator("#tgK").fill("0, 3, 19")
    page.locator("#tgDropList summary").click()
    search = page.locator("#tgColumnSearch")
    search.fill("no-such-input")
    expect(page.locator("#tgColumnEmpty")).to_be_visible()
    search.fill(tg_study.COLUMNS[0].lower())
    expect(page.locator("#tgColumnEmpty")).to_be_hidden()
    page.locator('[data-tg-list=drop][value="0"]').check()
    page.locator("[data-a=tgClearDrop]").click()
    expect(page.locator("[data-tg-list=drop]:checked")).to_have_count(0)
    page.locator('[data-tg-list=drop][value="0"]').check()
    expect(run).to_be_enabled()

    saved = download(page, "[data-a=tgSave]")
    plan = json.loads(saved)
    assert plan["split_seeds"] == [11, 37] and plan["model_seeds"] == [7, 19]
    assert plan["k"] == [0, 3, 19] and plan["interaction"] and plan["drop"] == [0]
    page.locator("#tgK").fill("5")
    page.locator("#tgPlanFile").set_input_files(
        {"name": "plan.json", "mimeType": "application/json", "buffer": saved}
    )
    expect(page.locator("#tgSource")).to_be_visible()
    page.locator("[data-tg-node=ablation]").click()
    expect(page.locator("#tgK")).to_have_value("0, 3, 19")
    assert json.loads(download(page, "[data-a=tgSave]")) == plan

    run_url = url.rsplit("/", 1)[0] + "/api/tg/run"
    training_requests = []
    page.on("request", lambda request: training_requests.append(request.url) if request.url == run_url else None)
    with page.expect_response(run_url, timeout=120_000) as pending:
        run.click()
    response = pending.value
    assert response.ok and response.request.post_data_json == {"source": "demo", "plan": plan}
    result = response.json()
    assert result["meta"]["source"] == "synthetic"
    assert result["meta"]["fits"] == tg_study.estimate(plan)
    expect(page.locator("#tgResults")).to_be_visible()
    manifest = json.loads(download(page, "[data-a=tgManifest]"))
    assert manifest == {"plan": plan, "meta": result["meta"]}
    check_plot(page, plan, result)
    page.locator("#views [data-a=tgTab][data-v=pairs]").click()
    page.locator('[data-a=tgVariant][data-v="D0"]').click()
    chosen = next(r for r in result["summary"] if r["model"] == "ridge" and r["variant"] == "D0")
    expect(page.locator(".tgMetrics b").first).to_have_text(f'{chosen["rmse"]:.2f}')
    expect(page.locator(".tgChosen td").last).to_have_text(f'{chosen["delta_rmse"]:+.3f}')
    page.locator("#tgResults details summary").first.click()
    expect(page.locator("#tgResults details li")).to_have_count(plan["folds"] * len(plan["split_seeds"]))
    csv = download(page, '[data-a=tgDownload][data-v="summary.csv"]')
    assert csv == b64decode(result["files"]["summary.csv"])
    with ZipFile(BytesIO(download(page, "[data-a=tgExport]"))) as bundle:
        assert json.loads(bundle.read("plan.json")) == plan
        assert bundle.read("source.txt").strip() == b"demo"
        assert "run.py" in bundle.namelist()

    # Returning to the previous canvas must preserve unsaved network edits.
    page.locator("#nav [data-a=deep]").click()
    expect(page.locator("#p5width")).to_have_value("16")
    page.locator("[data-a=p5tab][data-v=study]").click()
    page.locator("#blocks .brick[data-v=tg-seeds]").drag_to(page.locator("#center"))
    expect(page.locator("#tgSplitSeeds")).to_be_visible()
    assert json.loads(download(page, "[data-a=tgSave]")) == plan
    check_recovery(page, plan, result)
    assert training_requests == [run_url], "Restoring a completed experiment must not retrain it."
    page.locator("#nav [data-a=deep]").click()
    page.locator("#nav [data-a=dlBack]").click()
    page.locator("#blocks .brick[data-v=tg-ablation]").drag_to(page.locator("#center"))
    expect(page.locator("#tgBoard")).to_be_visible()
    page.locator("#nav [data-a=home]").click()
    expect(page.locator("#pool")).to_be_visible()
    print(f'Canvas, drag, plan, run, downloads and navigation passed ({result["meta"]["fits"]} fits).')


def main():
    errors = []
    server.TG_STUDY = tg_http
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http, sync_playwright() as pw:
        url = f"http://127.0.0.1:{http.server_port}/bench-v5"
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            desktop = browser.new_page(viewport={"width": 1530, "height": 980})
            desktop.on("pageerror", lambda e: errors.append(str(e)))
            check_canvas(desktop, url)
            # The default server permits planning and JSON downloads only.
            server.TG_STUDY = None
            desktop.reload()
            desktop.locator("#nav [data-a=dlBack]").click()
            desktop.locator("#blocks .brick[data-v=tg-features]").drag_to(desktop.locator("#center"))
            expect(desktop.locator("#tgService")).to_be_visible()
            expect(desktop.locator("[data-a=tgRun]")).to_be_disabled()
            expect(desktop.locator("[data-a=tgExport]")).to_be_disabled()
            offline = json.loads(download(desktop, "[data-a=tgSave]"))
            assert offline["interaction"] and not offline["k"] and offline["groups"] == ["M2"]
            assert len(offline["split_seeds"]) == len(offline["model_seeds"]) == 1
            phone = browser.new_page(viewport={"width": 360, "height": 640}, has_touch=True)
            phone.on("pageerror", lambda e: errors.append(str(e)))
            phone.goto(url + "#tg")
            phone.locator("[data-tg-node=seeds]").tap()
            seeds = phone.locator("#tgSplitSeeds")
            expect(seeds).to_be_in_viewport(ratio=0.95)
            seeds.fill("11,11")
            expect(phone.locator("#tgError")).to_be_in_viewport(ratio=0.95)
            expect(seeds).to_be_in_viewport(ratio=0.95)
            expect(phone.locator("[data-a=tgRemove][data-v=seeds]")).to_be_disabled()
            assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
            browser.close()
            assert not errors, errors
            print("Read-only mode and mobile editor passed. No uncaught page errors.")
        finally:
            http.shutdown()
            thread.join(timeout=2)


if __name__ == "__main__":
    main()
