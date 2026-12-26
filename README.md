# ML Bench · 机器学习建模工作台

把模型拼成积木，逐阶段选择要训练的层，再用同一份验证数据比较结果。首次体验可以直接运行内置示例，无需准备数据或安装 PyTorch。

[快速启动](#快速启动) · [组合与微调](#组合与微调) · [导入自己的数据](#导入自己的数据) · [正式建模](#正式建模) · [公开 PU 任务](#公开-pu-任务) · [数据与隐私](#数据与隐私) · [测试与开发](#测试与开发)

![ML Bench V5 组合画布。中央将一维卷积和 GRU 锁成组合，下方分别设置各阶段的训练范围，右侧为积木库。](docs/assets/bench-v5-canvas.webp)

## 快速启动

在仓库根目录运行以下命令。仅体验 V5 积木实验室时，服务端只需 Python 标准库。

```sh
python frontend/server.py 8771
```

保持终端运行，在浏览器打开 **[V5 积木实验室](http://127.0.0.1:8771/bench-v5)**。也可以从[工作台首页](http://127.0.0.1:8771/)点击「积木实验室」。这些地址指向你自己的电脑，需要先启动服务。

| 想做什么 | 从哪里开始 | 结果保存在哪里 |
| --- | --- | --- |
| 试一次预训练和微调 | 「积木组合」→「运行训练」 | 当前页面，可下载分阶段权重、方案和误差曲线 |
| 看表格分布、相关性和预测效果 | 「实验池」→「数据预览」→「快速验证」 | 浏览器本地，可导出图表、预测结果和原文件 |
| 比较多轮模型并保留复现证据 | 按[正式建模](#正式建模)启动预检和模块工作区 | 本地项目目录、模块 Git 仓库和轮次索引 |

## 组合与微调

先点击右上角的「运行训练」。默认示例用过去 24 个时间点预测下一点。再选中任一阶段，查看验证误差和每块积木的权重变化。

| 阶段 | 数据 | 1D CNN | GRU | 预测头 | 可训练参数 |
| --- | --- | --- | --- | --- | ---: |
| 预训练 | 模拟源序列 | 训练 | 训练 | 训练 | 473 |
| 只训练预测头 | 模拟目标序列 | 冻结 | 冻结 | 训练 | 9 |
| 局部微调 | 模拟目标序列 | 冻结 | 训练 | 训练 | 441 |

![分阶段训练结果。局部微调后，验证误差略升，冻结的卷积层权重保持不变。](docs/assets/bench-v5-results.webp)

**微调一定会改善预测吗？** 图中第 2、3 阶段用同一组目标验证窗口，RMSE 从 0.0919 升到 0.0943。可以点选第 2 阶段，选择「从此阶段继续」，调低学习率后重试。第 1 阶段使用另一条序列，分数不能直接参与比较。

- **改结构**：点击两块积木之间的链条来锁定或解开组合。选中 GRU 后，用「替换此块」保留前面的卷积层，或用「替换整组」换掉整个组合。
- **改训练范围**：点击表格中的「训练」或「冻结」。组合锁只影响移动和复用，每个阶段仍可单独冻结组内的某一块。点击阶段名可修改数据来源、轮数和学习率。
- **复用结构**：「保存组合」将组件顺序和通道存入「我的积木」。也可以通过「新建积木」搭建新卡、导入 JSON 或登记自己的 Python 算子。
- **保留结果**：更改结构或刷新前先导出组合方案和需要的阶段权重。卡片仅保存结构。续训要求积木编号、顺序、类型和宽度匹配，每个新阶段会重置优化器。

### 哪些模型可以直接运行

组合页支持顺序串联 1 至 6 个中间层、一个固定的标量预测头，以及最多 6 个训练阶段。浏览器可训练一维卷积、GRU、全连接、ReLU 和 Tanh 组成的网络。LSTM、Transformer 和自定义算子需导出 Python 模板，在本地安装 PyTorch 并接入实现。浏览器权重 JSON 与 Python 的 `.pt` 断点不能混用。

「单模型」用于查看网络结构、参数和配置。「试算记录」展示固定示例。查看当前组合的运行结果，请点左侧「训练结果」。

## 导入自己的数据

1. 打开「实验池」中的「数据预览」，导入 CSV、TSV 或 XLSX。Excel 读取第一个可见工作表，公式依赖文件已有的缓存值。
2. 检查缺失值、字段分布和字段关联。选择数值目标和特征，排除编号、由目标计算的字段以及预测时无法获得的信息。
3. 在「快速验证」选择岭回归、近邻回归或单隐层 MLP。支持 3、5、10 折和留一法。同一对象有多行记录时，指定分组列，确保整组留出。
4. 打开「对比绘图」，在相同折上比较预测散点、残差、误差分布、指标和逐折曲线。调整样式或导入 ML Bench 绘图模板 JSON，可导出 PNG、SVG 或 HTML 报告。

表格导入上限为 10 MB、5 万行、200 列、50 万个单元格。浏览器快速验证最多使用 2,000 条记录、15 个特征和 500 折。

**数据范围**：导入表格用于浏览器内的探索和快速验证。它不会自动替换组合页的模拟时序，也不会写入正式建模轮次。要用自己的时序数据训练组合网络，请导出 Python 脚本并接入训练与验证数据。

## 正式建模

正式工作区会记录数据版本、划分协议、算法源码和每轮指标。下面用[模拟 PU 拉伸强度数据](workbench/synthetic_pu.py)跑两轮对照。如已启动上面的 V5 服务，先在终端按 `Ctrl+C` 释放 8771 端口。

![正式建模工作区的轮次对比。岭回归和随机森林沿用相同的模拟数据、冻结划分与预处理。](docs/assets/pu-workbench-preview.webp)

在仓库根目录执行。以下命令使用 CI 验证过的 Python 3.13 环境，需要 Git。示例数据由固定种子生成。

```sh
python -m pip install -r requirements.txt -c constraints-ci.txt
python -m workbench.synthetic_pu --output-dir projects/demo/acceptance
python frontend/server.py 8771 --preflight-report projects/demo/acceptance/preflight.json --stage2-state projects/demo/state
```

打开[模拟 PU 冻结预检](http://127.0.0.1:8771/preflight)。重复生成时使用新的输出目录，避免覆盖已有的报告。

### 用模拟数据完成两轮对比

模拟任务包含 60 个配方，每个配方重复测量 3 次，共 180 条记录。预检按配方分组，把同一配方的重复测量放在同一划分。页面会显示排除的标识列，以及一列逐行复制了目标值的后测字段。

1. 在预检页查看「模拟 PU 拉伸强度回归」的输入、排除列和逐折分布，再点「进入模块接入与运行」。
2. 在「导入源码」选择「回归算法」，点「下载模板」取得 `ridge.py`。上传该文件，模块名称填「岭回归」，点「保存草稿」。
3. 在「校验与收录」选择刚保存的草稿，使用默认参数，点「检查模板并试跑」。两项通过后点「确认收录并提交 Git」。修改源码或参数后，需要重新校验对应草稿。
4. 在「冻结任务运行」选择模拟任务和「岭回归」，沿用默认预处理，点「运行并记录结果」。完成后，在「运行结果」查看两种验证指标和源码提交。
5. 将下方代码保存为 `forest.py`，同样按「回归算法」上传、试跑和收录，模块名称填「随机森林」。
6. 从岭回归结果点「从此轮开分支」。替换位置选「算法」，替换模块选「随机森林」，然后点「创建分支并运行」。对比区会显示父子连线和高亮的算法改动。两轮使用相同的冻结协议、随机种子和预处理，可各自开启或关闭。

<details>
<summary>随机森林算法模板</summary>

```python
from sklearn.ensemble import RandomForestRegressor

MODULE_API_VERSION = 1


def build_estimator(*, params, seed):
    return RandomForestRegressor(
        n_estimators=params.get("n_estimators", 80),
        random_state=seed,
        n_jobs=1,
    )
```

</details>

网页接收 UTF-8 的单个 `.py` 文件，最大 64 KiB。算法构造函数返回待拟合的 scikit-learn 实例。分类和预处理各有对应模板，支持的构造器与参数以页面为准。试跑使用合成小样本，正式运行用 Pipeline 在每个训练折内拟合预处理。

## 公开 PU 任务

| 任务 | 目标 | 固定版本数据 |
| --- | --- | --- |
| TPU 玻璃化转变温度回归 | `Tg` | [DMA4.csv](https://github.com/LCL0216/Machine-Learning-Frameworks/blob/5494ca182edbd698f49d4df3ee126bf540956aaa/github/DMA4/DMA4.csv) |
| 硬质 PU 泡沫密度二分类 | `Density_Level` | [classification_gopujian.csv](https://github.com/big-material/RPUF/blob/4792998614625c6cd2b2f598547a15996bc049c6/01-predict/03-classification/EXCEL/classification_gopujian.csv) |
| 硬质 PU 泡沫四象限多分类 | `Quadrant` | 与二分类共用同一份 CSV |

将两份原始 CSV 放在 `projects/pu-input/`，并将[来源清单](docs/public-pu-source-manifest.json)保存为同目录的 `source-manifest.json`。预检会核对文件哈希，以相同模型输入分组重复样本，并检查分类各折的类别覆盖。

```sh
python -m workbench.public_pu_preflight --source-dir projects/pu-input --output-dir projects/pu/acceptance
python frontend/server.py 8770 --preflight-report projects/pu/acceptance/preflight.json
```

### 审核并启用冻结任务

打开[公开 PU 冻结预检](http://127.0.0.1:8770/preflight)，逐项核对来源与 SHA-256、特征和排除原因、重复输入分组及切分统计。分类任务还要核对训练、开发验证、封存测试与每个内折的类别覆盖。回归采用分组切分，分类采用分组分层切分。默认种子为 42，开发验证和封存测试的目标比例各为 20%，训练部分采用 5 折。由于按组切分，实际比例以报告为准。分类缺少必需类别时，预检会报错并停止冻结。

人工审核通过后，停止预检服务，再使用下列命令启动模块工作区。

```sh
python frontend/server.py 8770 --preflight-report projects/pu/acceptance/preflight.json --stage2-state projects/pu/state
```

首次启动会在状态目录内写入 `approved-preflight.json`，绑定当前报告的 SHA-256。点击任一任务的「进入模块接入与运行」，运行页会预选该任务。保留验收目录里的 `preflight.json`、同级 `projects/` 和配套状态目录，即可接着使用原协议。数据更新后，请为新报告创建新的验收目录与状态目录。

### PU 预聚体黏度

从[论文作者的固定版本仓库](https://github.com/joepugar/viscosity-modeling/tree/57ede2b22f964a99d6467d627236c37d0a7231d2)下载 `FeatureSpaces.xlsx` 和 `ViscTempData.xlsx`，放在 `workbooks/`。

```sh
python -m pip install openpyxl
python -m scripts.prepare_pu_viscosity --source-dir workbooks --output-csv projects/viscosity.csv --provenance projects/viscosity-provenance.json
python -m workbench.pu_viscosity run --csv projects/viscosity.csv --provenance projects/viscosity-provenance.json --projects-root projects --source-dir workbooks
```

运行 `python frontend/server.py 8769 --workbench-project <上一步输出的项目目录>` 后打开[黏度对比页](http://127.0.0.1:8769/viscosity)。可按配方对照实测与预测、残差及实测黏度分布，切换开发留出和训练折外结果，并下载含算法、划分和回放说明的复现 ZIP。

<details>
<summary>Andrade 分支诊断</summary>

第 4 轮用每个训练配方的五个登记点拟合 Andrade 参数，第 5 轮改用该折训练配方的完整原始曲线。两轮使用同样的三个理化描述符训练 GPR 预测 B，在同一划分下对照。

```text
python -m workbench.pu_viscosity extend --project <项目目录> --source-dir workbooks
python -m workbench.pu_viscosity diagnose-andrade --project <项目目录> --source-dir workbooks
```

诊断将第 4、5 轮折外平方误差变化按配方和温度配对，并对照曲线拟合与 B 预测。

</details>

## DeepSeek Harness

通过 DSH 插件管理安装 `@local/ml-workbench-readonly`。先在独立网页完成公开数据验收，再将 DSH 配置指向同一份报告和状态目录。

| 配置项 | 对应内容 |
| --- | --- |
| `workbenchRoot` | 本仓库根目录。从仓库原位加载插件时可以自动探测，单独安装插件副本时应明确设置 |
| `pythonPath` | 已安装工作台依赖的 Python 解释器 |
| `projectsRoot` | 验收目录中的任务项目集合，例如 `projects/pu/acceptance/projects` |
| `preflightReport` | 冻结报告，例如 `projects/pu/acceptance/preflight.json` |
| `stage2State` | 含 `approved-preflight.json` 的状态目录，例如 `projects/pu/state` |
| `enableModuleActions` | 需要导入、收录和运行时设为 `true`，并通过本机所有者会话操作 |

| DSH 路径 | 当前功能 |
| --- | --- |
| `/_dsh/ml-workbench/preflight` | 三项公开 PU 预检、同页明细和任务预选 |
| `/_dsh/ml-workbench/modules` | 源码预览、检查、试跑、收录与冻结运行 |
| `/_dsh/ml-workbench/stage2` | 查看已保存的折外和开发验证结果 |

完整的横向流程树与黏度复现包在独立网页端打开。插件安装与路径配置见 [DSH 集成说明](plugins/deepseek-workbench/README.md)。

预检页缺少运行入口时，先核对报告是否通过验收、状态目录是否配套，再检查当前会话与 `enableModuleActions`。宿主启动后可运行下面的检查，端口按实际配置替换。

```sh
python scripts/_check_dsh_host.py --require --url http://127.0.0.1:8781
```

## 数据与隐私

V5 组合训练使用合成时序，回归示例和表格 MLP 使用固定种子的模拟 PU 数据。配套的[教学案例](integrations/materials-modeling-skills/examples)为虚构摆锤和瓷砖目录。公开论文任务需单独获取作者数据。

准备提交代码时，参考[隐私检查说明](PRIVACY.md)启用本地钩子。如果已配置其他钩子，请先合并原流程。

```sh
git config --local core.hooksPath .githooks
python3 -I scripts/privacy_check.py
```

本地检查覆盖暂存内容和待推送提交。GitHub Actions 在上传后复查，无法撤回已经公开的文件。发布截图、训练结果或压缩包前，请人工确认内容、元数据与来源。

- 网页服务监听本机回环地址。源码、状态、模型和运行数据保存在本地。建议把工作数据放在 Git 已忽略的 `projects/` 或 `workbooks/`。
- 模型包里的示例 CSV 由特征类型生成。模型文件和逐行预测可能包含训练衍生信息，分享前按项目的数据使用范围核对。
- PU 论文原始数据向作者仓库获取，按来源条款使用。本仓库保留来源、版本和 SHA-256。

### 结果与证据

| 内容 | 如何解读或定位 |
| --- | --- |
| 折外验证（OOF） | 每个训练样本的预测来自未用它拟合的模型。比较同一冻结协议下的轮次时，可同时看逐折均值和合并折外指标 |
| 开发验证 | 在训练部分重新拟合后，对单独的开发集评分，检查折外表现能否延续 |
| 运行产物 | 任务项目的 `runs/<运行ID>/` 中包含 `run_summary.json`、`metrics.json`、`fold_metrics.csv`、`predictions.csv` 等 |
| 模块和轮次 | 状态目录的 `modules/modules.git` 保存源码，状态目录的 `runs/` 保存网页使用的轮次索引 |
| 封存测试 | 预检显示分配统计，模型指标留给最终评估 |

公开 PU 回归的主指标为 RMSE，越低越好。分类为平衡准确率，越高越好。对比模块替换的效果时，核对两轮使用相同的数据版本、冻结协议和评分口径。

### 导出回归模型与报告

从预检报告的 `artifacts.project` 找到相对于验收报告的项目目录，并用网页记录里的运行与协议编号替换下列占位值。

```sh
python -m workbench model.export --project PROJECT --run RUN_ID --out projects/export-model
python -m workbench model.predict --package projects/export-model --csv projects/export-model/example_input.csv
python -m workbench report.build --project PROJECT --protocol PROTOCOL_ID --out projects/report.html
```

模型包包含模型、特征定义、合成示例 CSV、预测脚本和哈希清单。上例用合成输入检查数值型回归输出，正式预测时按特征清单提供数据。黏度网页的复现 ZIP 还附有该案例的算法、划分记录和回放命令。

## 测试与开发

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
| `plugins/deepseek-workbench/` | DSH 适配及其 Host 路由 |
| `integrations/` | MMS 契约、门禁和冻结验证集成 |
| `scripts/`、`tests/` | 数据准备、验证、制图和回归测试 |

`python frontend/server.py --dump` 可检查六份旧版验证快照的完整性。需要查看历史回放或 MMS 门禁时，可运行 `python frontend/server.py --project tests/fixtures/mms_credit`，打开 [MMS 门禁](http://127.0.0.1:8000/#project)。旧版快照记录聚合结果与配置。

</details>

项目代码采用 [MIT 许可证](LICENSE)。感谢玻尔（Bohrium）提供 Token 支持。
