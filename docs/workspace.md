# 安装与实验树

[首页](../README.md) · [启动与实验树](workspace.md) · [画布指南](canvases.md) · [正式建模](modeling.md) · [开发与测试](../CONTRIBUTING.md)

## 快速启动

**两种安装方式打开同一套工作台**。独立版直接在浏览器使用，插件版在 DeepSeek Harness Web 的主区域使用。建议使用 Python 3.12 或 3.13。

首次安装时，先克隆仓库并进入项目目录。

```sh
git clone https://github.com/YueQiandesedianzi/ML-Bench.git
cd ML-Bench
```

<details>
<summary>已有旧版仓库？更新远程地址即可，无需重新克隆</summary>

在原项目目录下执行以下命令。若使用自己的 fork，请保留自己的 origin 地址。

```sh
git remote set-url origin https://github.com/YueQiandesedianzi/ML-Bench.git
git remote -v
```

</details>

为两种启动方式准备同一个虚拟环境，按系统选择激活命令。

```sh
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell 改用 .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-tg.txt
```

### 方式一 · 独立安装

```sh
python lab.py
```

浏览器会打开 [本机实验工作台](http://127.0.0.1:8772/lab)。首次使用直接点右上角「运行实验」即可，默认使用虚构数据。退出服务用 Ctrl+C。可加 `--no-open` 关闭自动打开浏览器。

### 方式二 · 安装为 DeepSeek Harness 插件

已安装 `dsh` 时，运行 `python lab.py --harness`。没有安装时，可以用 Node.js 24 和 npm 把验证过的版本安装到仓库旁边。

```sh
npm install --prefix ../mlbench-dsh-runtime --no-save @deepseek-ai/dsh@0.3.0-rc.5
python lab.py --harness --dsh "../mlbench-dsh-runtime/node_modules/@deepseek-ai/dsh/lib/bin.js"
```

打开终端给出的 Harness 地址，在左侧点 **ML Bench**。此命令临时加载插件，退出后不改宿主的插件列表。想长期保留入口，按[长期安装步骤](../plugins/deepseek-lab/README.md#方式二--长期安装到-web-配置)在插件管理器里添加本仓库的 `plugins/deepseek-lab` 目录，之后用 `python lab.py --allow-harness-frame` 配合 Harness Web 启动。两种方式共用 8772 端口，一次启动一种即可。

![实际安装插件后的 DeepSeek Harness Web。左侧导航选中 ML Bench，主区域显示实验树与组合网络的分阶段训练结果。](assets/lab-harness.webp)

## 在分支里问 DeepSeek

默认的「本地规则」可离线解读划分、消融和指标。要使用在线问答，在启动 Python 的终端里设置环境变量 `ML_BENCH_API_KEY`，再选择下面一条命令。请用系统的密钥管理工具注入，避免把密钥写进仓库或命令历史。

```sh
python lab.py --ai deepseek
python lab.py --harness --ai deepseek
```

工作台直接调用 [DeepSeek API](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)，默认 `deepseek-flash`，另可加 `--model deepseek-v4-pro`。这会产生 API 用量。工作台独立管理会话，不读取 Harness 的凭据或聊天记录。

每次发送前都要确认。模型会收到本次问题、当前路径最近 12 轮问答（含当时附过的摘要），以及这次主动附上的实验摘要。可先点「附实验摘要」核对指标。笔记、平行方案、工作簿和实验附件不会自动发送。请勿在问题里粘贴敏感内容。模型只能回答问题，训练与删除都由你操作。

## 实验树与对比

桌面默认左侧 **35%** 看分支与对话，右侧 **65%** 搭积木、看结果。拖动分隔条可调宽度，双击复位，点左栏右上角的按钮一键收起。小屏幕可在画布与对话间切换。

在左上角切换画布，五个入口共用一棵实验树。只有成功运行才会留下实验节点。普通问答与笔记留在所在分支，浏览示例、调整参数和取消训练都不会增加实验次数。

| 画布 | 何时留节点 | 回到节点后可以做什么 |
| --- | --- | --- |
| Tg 消融 | 完成多种子特征消融 | 查看各特征组、模型和种子的指标，下载报告与图表 |
| 数据与验证 | 对示例或导入的 CSV、TSV、XLSX 完成快速验证 | 回看配置和指标，核对原表后可再次验证 |
| 积木组合 | 浏览器完成分阶段训练 | 查看冻结状态、各阶段指标和权重，选一个阶段继续训练 |
| 回归试跑 | 执行内置方案的预计算回放 | 查看当时的方案和预计算结果，表中会标明来源 |
| 单模型设计 | 设计可通过「新建分支」留作草稿 | 恢复结构和参数，固定试算示例不计为新实验 |

**试一次平行对比**

1. 从「数据与验证」进入示例数据，用岭回归做一次快速验证。
2. 选中刚才的节点，点「新建分支」，改用 MLP，保持目标列和划分不变，再运行。也可以切换到另一种画布继续实验。新分支继承分叉时的上下文，后续对话各自独立。
3. 打开「分支总览」，点击卡片恢复配置与结果。勾选两次验证，在「横向对比」中切换基准或导出 CSV。对比页的选择不会修改原实验。

![分支总览。模拟数据上的 Tg 消融、组合网络续训、回归试跑和表格验证共用同一棵树。](assets/lab-branches.webp)

跨画布可并排查看，但不同单位、任务或验证条件下的误差不宜直接相减。下图中 Tg 目标使用 K，表格目标使用 MPa，组合网络输出无量纲。条件不匹配时，表格保留原值并提示原因。截图中的数据均为模拟示例。

![横向对比。六次运行的来源、误差、输入和划分条件，不可直接对比的列不计算差值。](assets/lab-compare.webp)

### 本地档案与删除

默认档案为本机用户目录下的 `.ml-bench/default/lab.sqlite3`，未加密。两种安装方式指向同一目录即可接着工作。另开课题可加 `--workspace ~/ml-bench-projects/trial-02`。只可删除末端实验或尚未运行的草稿。确认框列出专属问答、笔记、实验和文件数量。删除只清理该节点的记录与库内附件，保留共享历史、其他分支、导入原件和已下载文件。

### 再次训练需要哪些文件

导入表格的快速验证只保存列位置、配置、文件指纹和汇总指标。原表、文件名、原始列名和逐行预测不写入实验档案。再次验证时须选择内容一致的原表。Tg 论文补充表也需在重新训练前选择。外部导入的起始权重若无法从祖先实验恢复，需重新选择匹配的权重。切换节点前可用「新建分支」保留当前配置。正式项目的建模轮次仍独立管理。

## 常见问题

| 情况 | 处理办法 |
| --- | --- |
| 关掉服务以后如何回来？ | 在相同工作区启动 `python lab.py`，选中之前的节点。迁移前先停服，再备份整个工作区。 |
| 本机端口被占用 | 独立版可用 `python lab.py --port 8782`。插件版请先释放 8772。 |
| 想先浏览，不安装科学计算依赖 | 试用[轻量画布](canvases.md#轻量画布)。该模式不会写入实验树。 |
| 看不到分类任务或模块收录 | 进入[正式建模工作区](modeling.md)。它使用单独的项目目录与运行记录。 |
| 插件打开后只有预检和回放 | 核对插件目录。实验树使用 `plugins/deepseek-lab`，项目回放使用 `plugins/deepseek-workbench`。 |
