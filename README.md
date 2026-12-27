![ML-Bench · 可视化机器学习实验工作台。让同一份数据走过两条实验分支，再并排比较结果。](docs/assets/overview.svg)

<p align="center">
  <a href="https://github.com/YueQiandesedianzi/ML-Bench/actions/workflows/check.yml"><img src="https://github.com/YueQiandesedianzi/ML-Bench/actions/workflows/check.yml/badge.svg?branch=main" alt="自动化测试"></a>
  <a href="https://github.com/YueQiandesedianzi/ML-Bench/actions/workflows/privacy.yml"><img src="https://github.com/YueQiandesedianzi/ML-Bench/actions/workflows/privacy.yml/badge.svg?branch=main" alt="隐私检查"></a>
  &nbsp; <a href="LICENSE">MIT</a> &nbsp;·&nbsp; <a href="docs/quickstart.en.md">English</a>
</p>

**ML-Bench** 让你从一次实验分出多个方案。保留同一份数据和划分，换一组特征、一个回归器或几层网络，再把结果并排看。每条分支都能找回当时的配置、指标和讨论。

<p align="center">
  <a href="#快速启动">快速启动</a>　·　<a href="#功能一览">功能一览</a>　·　<a href="#第一个实验">第一个实验</a>　·　<a href="#正式建模与复现">正式建模与复现</a>　·　<a href="CONTRIBUTING.md">参与开发</a>
</p>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/lab-branches.webp">
  <img src="docs/assets/lab-tour.webp" alt="从实验树依次查看 Tg 消融、回归试跑、网络设计、积木组合和数据验证，最后横向比较各分支" width="100%">
</picture>

<p align="center">
  19 秒浏览五个画布与实验树　·　<a href="docs/canvases.md">逐屏查看</a>　·　<a href="https://github.com/YueQiandesedianzi/ML-Bench/raw/refs/heads/main/docs/assets/bench-v5-tg.mp4">观看 59 秒操作视频</a>
</p>

## 快速启动

建议使用 Python 3.12 或 3.13。独立版在本机运行，无需配置 API 密钥。

```sh
git clone https://github.com/YueQiandesedianzi/ML-Bench.git
cd ML-Bench
python -m venv .venv
```

macOS / Linux 执行 `source .venv/bin/activate`，Windows PowerShell 执行 `.\.venv\Scripts\Activate.ps1`。然后运行以下两条命令，打开 [本地工作台](http://127.0.0.1:8772/lab)。

```sh
python -m pip install -r requirements-tg.txt
python lab.py
```

**接入 DeepSeek Harness**　已安装 `dsh` 时，将最后一条命令换成 `python lab.py --harness`，从 Harness Web 左侧打开 **ML Bench**。两种方式共用同一份本地档案，启动一种即可。

[从零安装或切换旧仓库](docs/workspace.md#快速启动) · [长期安装插件](plugins/deepseek-lab/README.md) · [开启在线问答](docs/workspace.md#在分支里问-deepseek) · [常见问题](docs/workspace.md#常见问题)

## 功能一览

**五个画布，共用一棵实验树。** 在左上角切换画布，左侧查看分支和对话，右侧搭建实验。分隔条可以拖动，侧栏也可以收起。

| 你想做什么 | 打开画布 | 能得到什么 |
| --- | --- | --- |
| 检查自己的数据 | [数据与验证](docs/canvases.md#数据与验证) | 导入 CSV、TSV、XLSX，查缺失、分布和相关性。用岭回归、近邻或 MLP 做 3、5、10 折或留一验证，可按组留出 |
| 了解不同算法 | [回归试跑](docs/canvases.md#回归试跑) | 在模拟案例里切换 12 种回归器和 7 种附加处理，回放预计算结果，导出 HTML 报告 |
| 找出有用的特征 | [Tg 消融](docs/canvases.md#多种子消融) | 比较交互项、特征数量、整组特征和逐列删除。分别改变划分种子与模型种子，查看同一折上的误差变化 |
| 搭建并微调网络 | [积木组合](docs/canvases.md#积木组合) | 组合 1D CNN、GRU 和全连接层，在模拟序列上分阶段训练、冻结、解冻与续训。含 LSTM 或 Transformer 的组合可导出到 PyTorch 运行 |
| 选择网络结构 | [单模型设计](docs/canvases.md#单模型设计) | 浏览 16 种结构，检查通道、窗口与参数量，保存设计草稿。试算曲线为固定示例 |

| [实验树与横向对比](docs/workspace.md#实验树与对比) | [分支内问答与 Harness](docs/workspace.md#在分支里问-deepseek) |
| --- | --- |
| [![横向比较六次运行的来源、划分和误差](docs/assets/lab-compare.webp)](docs/assets/lab-compare.webp) | [![在 Harness 内查看分阶段训练，沿当前分支提问](docs/assets/lab-harness.webp)](docs/assets/lab-harness.webp) |
| 从任一节点开平行方案，勾选多轮切换基准、导出 CSV。条件不匹配时只并排展示，不计算差值。 | 问答和笔记留在分支内。默认使用本地规则，在线提问需逐次确认，可先预览要附上的实验摘要。 |

**记录与删除**　成功运行才新增实验节点。只能删除末端实验或草稿，清理范围限于该节点的记录和专属附件。其他分支、导入原件和已下载文件都保留。

**[绘图与导出](docs/canvases.md#绘图与导出)**　从预测散点、残差、误差分布、指标对比和逐折曲线中选图。可编辑或导入 JSON 模板，导出 PNG、SVG，另存原表与逐行预测。导入表的逐行预测需在切换节点前下载。

## 第一个实验

**预测玻璃化转变温度（Tg）时，知道测试方式有帮助吗？** 在「数据与验证」导入 [toy-tg.csv](docs/tutorial/toy-tg.csv)。36 个虚构配方各有两次测量。目标选 `Tg_K`，按 `group_id` 做 5 折验证，让同一配方的两行始终留在同一组。

| 运行 | 这次只改什么 | 折外 RMSE ↓ | MAE ↓ | R² ↑ |
| --- | --- | ---: | ---: | ---: |
| 岭回归 · 4 列 | 先用配方与工艺特征 | 7.280 K | 6.094 K | 0.886 |
| 岭回归 · 6 列 | 加入 DSC、DMA 测试方式 | **5.475 K** | **4.331 K** | **0.935** |
| 近邻回归 · 6 列 | 保持输入不变，替换算法 | 6.777 K | 5.338 K | 0.901 |

前两轮看特征，后两轮看算法。这个例子在生成数据时人为加入了测试方式的差异，仅用于练习。用自己的数据时，先确认测试方式在预测前就已知。

[跟着截图完成三轮对照](docs/tutorial/first-run.md) · [下载绘图模板](docs/tutorial/tg-parity.json) · [查看 Lu Jin 等人论文的复现范围](docs/tutorial/jin-tg.md#复现范围)

## 正式建模与复现

需要留存数据版本、算法源码和逐折结果时，进入[正式建模工作区](docs/modeling.md)。它使用独立的项目目录和启动命令，快速验证不会自动登记为正式轮次。

| 任务 | 入口 |
| --- | --- |
| 冻结样本与划分，校验并登记自定义 Python 模块，从旧轮次替换算法 | [用模拟 PU 数据跑两轮](docs/modeling.md#用模拟数据完成两轮对比) |
| 做回归、二分类、多分类，核对字段与来源版本 | [公开 PU 任务](docs/modeling.md#公开-pu-任务) · [预聚体黏度分析](docs/modeling.md#pu-预聚体黏度) |
| 复核折外与开发集指标，打包回归模型、预测脚本和报告 | [结果与证据](docs/modeling.md#结果与证据) · [命令行](docs/modeling.md#命令行) |
| 独立使用画布，接入已有建模流程或回看历史项目 | [轻量画布](docs/canvases.md#轻量画布) · [MMS 集成](docs/集成方案-materials-modeling-skills.md) · [项目回放插件](docs/modeling.md#旧版-deepseek-harness-项目回放插件) |

## 数据、贡献与许可

内置练习使用模拟数据。论文数据请按原作者条款另行获取。工作台默认将档案保存在本机，未加密。分享前请核查截图、模型和逐行预测，并启用[提交前隐私检查](PRIVACY.md)。

[开发与测试](CONTRIBUTING.md) · [架构说明](docs/架构说明.md) · [报告问题](https://github.com/YueQiandesedianzi/ML-Bench/issues)

感谢 [Anionex / TreeAI](https://github.com/Anionex/treeAI)。实验树布局和按祖先路径构建对话上下文改编自 [ChatFlow.tsx](https://github.com/Anionex/treeAI/blob/2d04c4ecd43a9fdc8e5b875ed4ff1e6e14b4ce49/src/components/ChatFlow.tsx)。本仓库保留了 [MIT 许可证与版权声明](docs/licenses/TreeAI-MIT.txt)。

项目代码采用 [MIT 许可证](LICENSE)。感谢玻尔（Bohrium）提供 Token 支持。
