# 开发与贡献

[返回项目首页](README.md) · [画布指南](docs/canvases.md) · [正式建模](docs/modeling.md) · [隐私检查](PRIVACY.md)

先用模拟数据复现问题。提交改动时，请说明影响哪个入口、如何验证、是否改变实验档案或导出格式。界面调整请附模拟数据截图。

## 数据与隐私

V5 组合训练使用合成时序，回归示例和内置表格 MLP 示例使用固定种子的模拟 PU 数据。配套的[教学案例](integrations/materials-modeling-skills/examples)为虚构摆锤和瓷砖目录。公开论文任务需单独获取作者数据。

准备提交代码时，参考[隐私检查说明](PRIVACY.md)启用本地钩子。如果已配置其他钩子，请先合并原流程。

```sh
git config --local core.hooksPath .githooks
python3 -I scripts/privacy_check.py
```

本地检查覆盖暂存内容和待推送提交。GitHub Actions 在上传后复查，无法撤回已经公开的文件。发布截图、训练结果或压缩包前，请人工确认内容、元数据与来源。

- 网页服务监听本机回环地址。源码、状态、模型和运行数据保存在本地。建议把工作数据放在 Git 已忽略的 `projects/` 或 `workbooks/`。
- 模型包里的示例 CSV 由特征类型生成。模型文件和逐行预测可能包含训练衍生信息，分享前按项目的数据使用范围核对。
- PU 论文数据从作者仓库或补充材料获取，按来源条款使用。本仓库保留来源、版本和 SHA-256。

## 测试与开发

在仓库根目录创建并激活虚拟环境。建议使用 Python 3.13、Node.js 24 和 Git。

```sh
python -m pip install -r requirements.txt -c constraints-ci.txt -r requirements-tg.txt playwright==1.62.0
python -m playwright install chromium
```

实验树测试全程使用临时目录、模拟数据和模拟模型响应。最后两项需要安装 Playwright 和 Chromium，也可通过 `CHROME_PATH` 指向现有浏览器。

```sh
python -m unittest tests.test_lab_http tests.test_lab_store tests.test_lab_network tests.test_lab_tables -v
python plugins/deepseek-lab/test_launch.py
node --test tests/test_lab_tree.mjs plugins/deepseek-lab/client.test.mjs
python scripts/check_lab.py
python scripts/check_lab_canvases.py
```

为最后一条命令加上 `--captures ../lab-screenshots` 可保留五个画布、分支总览、横向对比和删除确认的浏览器截图。

消融画布的组合测试可运行 `node --test tests/test_tg_plan.mjs`。安装实验依赖、Playwright 和 Chromium 后，运行 `python scripts/check_tg_canvas.py` 可用虚构数据自动检查拖放、训练、导出和移动端。

前端入口见 [V5 页面](frontend/bench-v5.html)、[交互逻辑](frontend/bench-v5.js)和[训练线程](frontend/bench-v5-worker.js)。本地开发建议使用 Python 3.13、Node.js 24 和 Git。

```sh
python -m unittest discover -s tests -v
python tests/test_release.py -v --run-prototypes
node --test tests/test_dsh_preflight_data.mjs
```

隔离测试会在临时目录重跑原型。系统图、门禁和制图步骤见[架构说明](docs/架构说明.md)、[开发说明](docs/开发说明.md)、[MMS 集成](docs/集成方案-materials-modeling-skills.md)及[测试报告](docs/测试报告.md)。

<details>
<summary>单独检查冻结划分、模块收录、轮次分支和界面</summary>

```sh
python -m unittest tests.test_stage1_frozen_classification tests.test_module_registry tests.test_stage3_branch -v
python scripts/_gen_architecture.py --check
```

界面检查需要 Chrome 和 Node.js（CI 使用 24）。先在一个终端启动带测试夹具的服务，再在另一个终端运行检查。

```sh
python frontend/server.py 8766 --project tests/fixtures/mms_credit
node scripts/_check_ui.mjs --url http://127.0.0.1:8766 --require-gate
```

</details>

<details>
<summary>维护入口和旧版验证快照</summary>

| 目录 | 内容 |
| --- | --- |
| `workbench/` | 数据、冻结协议、模块登记、运行和复现导出 |
| `frontend/` | V5 积木实验室、预检、模块工作区、轮次树与黏度分析 |
| `plugins/deepseek-lab/` | 实验树和画布的 Harness Web 面板 |
| `plugins/deepseek-workbench/` | DSH 适配及其 Host 路由 |
| `integrations/` | MMS 契约、门禁和冻结验证集成 |
| `scripts/`、`tests/` | 数据准备、验证、制图和回归测试 |

`python frontend/server.py --dump` 可检查六份旧版验证快照的完整性。需要查看历史回放或 MMS 门禁时，可运行 `python frontend/server.py --project tests/fixtures/mms_credit`，打开 [MMS 门禁](http://127.0.0.1:8000/#project)。旧版快照记录聚合结果与配置。

</details>
