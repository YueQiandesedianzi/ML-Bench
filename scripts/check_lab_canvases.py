"""Validate every V5 experiment-tree adapter with synthetic inputs in a fresh local lab.

Run from the repository root with the dependencies in check_lab.py.
Pass --captures DIR for desktop screenshots of the exercise, using the full Tg preset
for a more legible ablation plot. No workspace, API key or live provider is needed.
"""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from check_lab import Lab, check_count, fork, make_server, message, run, tg_study


class Exercise:
    def __init__(self, page, captures):
        self.page = page
        self.captures = captures
        self.total = 0
        self.locate = page.locator
        self.canvas = page.frame_locator("#canvas").locator
        self.picker = self.locate("#canvasPicker")
        expect(self.locate("#fork")).to_be_enabled()
        check_count(page, 0)

    def click(self, name, value=None):
        selector = f'[data-a="{name}"]'
        if value is not None:
            selector += f'[data-v="{value}"]'
        self.canvas(selector + ":visible").first.click()

    def shot(self, name):
        if self.captures:
            self.page.mouse.move(3, 3)
            expect(self.canvas("#toast.show")).to_have_count(0)
            expect(self.locate("#toast")).to_be_hidden()
            self.page.screenshot(path=self.captures / f"{name}.png", animations="disabled", caret="hide")
            print("Captured", name, flush=True)

    def opened(self, node):
        self.locate(f'.treeItem button[data-node="{node}"]').click()
        expect(self.locate(f'.chosen button[data-node="{node}"]')).to_be_visible()
        expect(self.locate("#send")).to_be_enabled()

    def begin(self, canvas, title, note):
        if self.total:
            self.opened("root")
        self.picker.select_option(canvas)
        fork(self.page, title, self.total)
        expect(self.picker).to_have_value(canvas)
        message(self.page, note, self.total, note=True)

    def recorded(self):
        self.total += 1
        expect(self.locate("#count")).to_have_text(str(self.total), timeout=120_000)
        expect(self.locate("#send")).to_be_enabled()
        check_count(self.page, self.total)
        return self.locate(".chosen .open").get_attribute("data-node")

    def ask(self, text, expected):
        message(self.page, text, self.total)
        expect(self.locate("#thread .answer").last).to_contain_text(expected)

    def tg(self):
        self.begin("tg", "Tg · 特征消融", "固定分组规则，只改变描述符数量。")
        self.shot("01-tg-board")
        if self.captures:
            for key in ("source", "seeds", "features", "models", "ablation"):
                self.click("tgSelect", key)
                self.shot("02-tg-" + key)
            self.click("tgRun")
        else:
            plan = dict(tg_study.default_plan(), models=["ridge"], groups=["M2"], k=[3],
                        split_seeds=[11], model_seeds=[7], folds=3, interaction=False)
            run(self.page, plan, 1)
        node = self.recorded()
        expect(self.canvas("#tgResults")).to_be_visible()
        message(self.page, "减少特征列数，误差会怎么变？", self.total)
        self.shot("03-tg-results")
        self.click("tgTab", "pairs")
        self.shot("04-tg-pairs")
        return node

    def network(self):
        self.begin("network", "时序 · 分阶段训练", "先预训练，再冻结编码器，最后只解冻部分网络。")
        expect(self.canvas(".p5plan")).to_be_visible()
        self.shot("05-network-board")
        if self.captures:
            self.click("p5new")
            self.click("p5make")
            self.canvas("#p5name").fill("卷积时序编码器")
            for key in ("conv", "relu", "gru"):
                self.canvas("#p5next").select_option(key)
                self.click("p5cardAdd")
            self.shot("06-network-card")
            self.click("close")
            self.click("p5stage", "2")
            self.shot("07-network-stage")
            self.click("close")
        self.click("p5run")
        node = self.recorded()
        phase = self.canvas(".p5phase strong")
        expect(phase).to_have_count(3)
        scores = phase.all_text_contents()
        self.ask("冻结是否生效，要看哪些指标？", "可训练参数")
        self.shot("08-network-results")
        self.click("p5view", "1")
        self.shot("09-network-freeze")
        self.click("p5use")
        expect(self.canvas(".p5plan .p5stage")).to_have_count(1)
        fork(self.page, "时序 · 续训", self.total)
        expect(self.canvas(".p5plan")).to_contain_text("已载入权重")
        self.shot("10-network-resume")
        self.click("p5run")
        self.recorded()
        expect(phase).to_have_count(1)
        expect(phase.first).to_have_text(scores[-1])
        if self.captures:
            self.click("close")
            self.click("p5export")
            self.shot("11-network-export")
        return node, scores

    def architecture(self):
        self.begin("architecture", "Transformer · 结构设计", "选择时序模型，先看输入窗口和预测步数。")
        self.click("pick", "net-transformer")
        self.ask("这个结构在运行前要检查什么？", "单模型设计")
        self.shot("12-architecture")
        self.click("dlView", "logs")
        self.shot("13-architecture-log")
        self.click("dlChart", "prediction")
        self.shot("14-architecture-forecast")
        check_count(self.page, self.total)
        # The example curve is read-only. Only its draft may be removed.
        self.locate("[data-delete]").click()
        self.locate("#confirm").click()
        expect(self.locate(".draftRow")).to_have_count(0)

    def regression(self):
        self.begin("regression", "回归 · 支持向量", "保留数据划分和预处理，单独替换回归模型。")
        self.shot("15-regression-pool")
        if self.captures:
            self.click("split")
            self.shot("16-regression-split")
            self.click("close")
        self.click("pick", "svr")
        self.click("run")
        node = self.recorded()
        expect(self.canvas("#nodeB")).to_contain_text("支持向量回归")
        score = self.canvas("#nodeB .big").inner_text()
        self.ask("这次试跑使用哪种验证方式？", "预计算")
        self.shot("17-regression-replay")
        if self.captures:
            self.click("view", "guide")
            self.shot("18-regression-guide")
            self.click("view", "compare")
            self.shot("19-regression-pair")
            for action in ("history", "analysis", "export"):
                self.click(action)
                self.shot("20-regression-" + action)
                self.click("close")
        return node, score

    def quick(self):
        self.begin("quick", "表格 · 岭回归", "同一配方的多次测量放在同一折，避免信息泄漏。")
        self.click("edaView", "fields")
        self.click("column3", "8")
        self.shot("21-data-distribution")
        self.click("edaView", "assoc")
        self.shot("22-data-correlation")
        self.click("edaView", "table")
        self.shot("23-data-rows")
        self.click("edaView", "try")
        self.click("localModel", "ridge")
        self.click("quickRun")
        node = self.recorded()
        score = self.canvas(".values3 b").all_text_contents()
        assert len(score) == 3
        self.ask("特征选择和分组有什么注意事项？", "RMSE")
        self.shot("24-quick-ridge")
        fork(self.page, "表格 · MLP", self.total)
        self.click("localModel", "localmlp")
        self.click("quickRun")
        mlp = self.recorded()
        expect(self.canvas(".values3 b")).to_have_count(3)
        self.shot("25-quick-mlp")
        self.click("quickPlot")
        self.shot("26-export-style")
        self.click("editPage", "template")
        self.shot("27-export-template")
        check_count(self.page, self.total)
        return node, score, mlp

    def imported_table(self):
        self.begin("quick", "表格 · 本地导入", "使用模拟表格，验证归档和文件核对。")
        requests = []
        self.page.on("request", lambda r: requests.append(r.post_data or "") if "/api/lab" in r.url else None)
        data = ("trial_feature,sensor_input,trial_target\n" +
                "".join(f"{i%7},{i/7+0.271828},{i*.25}\n" for i in range(31))).encode()
        sample = {"name": "sample-table.csv", "buffer": data, "mimeType": "text/csv"}
        upload = self.canvas("#localFile")
        upload.set_input_files(sample)
        expect(self.canvas(".dataSource3")).to_contain_text(sample["name"])
        self.click("edaView", "try")
        self.click("quickRun")
        node = self.recorded()
        score = self.canvas(".values3").text_content()
        self.opened("root")
        self.opened(node)
        expect(self.canvas("#archivedTable .values3")).to_have_text(score)
        self.shot("31-import-archive")
        upload.set_input_files(dict(sample, buffer=data+b"\n"))
        expect(self.canvas("#importHint")).to_contain_text("文件与原表不符")
        upload.set_input_files(sample)
        expect(self.canvas("#importHint")).to_contain_text("已核对文件")
        self.shot("32-import-verified")
        check_count(self.page, self.total)
        for token in (sample["name"], "trial_feature", "sensor_input", "trial_target", "0.271828"):
            assert token not in "".join(requests)

    def verify(self):
        tg = self.tg()
        network, net_scores = self.network()
        self.architecture()
        pool, result = self.regression()
        ridge, quick_scores, mlp = self.quick()
        self.locate('[data-view="map"]').click()
        expect(self.locate("#graph [data-pick]")).to_have_count(self.total)
        if self.captures:
            for _ in range(3):
                self.locate("#zoomIn").click()
        self.shot("28-tree")
        self.locate("#toCompare").click()
        expect(self.locate(".lc-score td")).to_have_count(self.total)
        expect(self.locate(".lc-delta td.lc-warn")).to_have_count(5)
        self.shot("29-compare")
        self.locate('.lc-meta button[aria-label^="#05"]').click()
        expect(self.locate(".lc-delta td.lc-warn")).to_have_count(4)
        expect(self.locate(".lc-delta td").last).not_to_contain_text("—")
        for checkbox in self.locate(".lc-choices input").all()[:4]:
            checkbox.uncheck()
        expect(self.locate(".lc-score td")).to_have_count(2)
        self.shot("29-compare-pair")
        self.page.reload()
        expect(self.locate("#fork")).to_be_enabled()
        check_count(self.page, self.total)
        self.opened(tg)
        expect(self.canvas("#tgResults")).to_be_visible()
        self.opened(pool)
        expect(self.canvas("#nodeB .big")).to_have_text(result)
        self.opened(mlp)
        expect(self.canvas(".values3")).to_be_visible()
        self.locate("[data-delete]").click()
        self.shot("30-delete")
        self.locate("#confirm").click()
        self.total -= 1
        check_count(self.page, self.total)
        self.opened(ridge)
        expect(self.canvas(".values3 b")).to_have_text(quick_scores)
        self.opened(network)
        expect(self.canvas(".p5phase strong")).to_have_text(net_scores)
        expect(self.locate("#thread")).not_to_contain_text("同一配方的多次测量")
        check_count(self.page, self.total)
        self.imported_table()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, help="optional directory for synthetic desktop screenshots")
    args = parser.parse_args()
    if args.captures:
        args.captures.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as storage, make_server(Lab(storage), port=0) as http, sync_playwright() as pw:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            page = browser.new_page(viewport={"width": 1820, "height": 1080}, locale="zh-CN",
                                    reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{http.server_port}/lab")
            Exercise(page, args.captures).verify()
            browser.close()
            assert not errors, errors
            print("All canvas switches, run counts, comparison, restores and isolated deletion passed.")
        finally:
            http.shutdown()
            thread.join(timeout=3)


if __name__ == "__main__":
    main()
