# ML-Bench · 机器学习建模工作台

用积木搭建模型，从一张表开始检查数据、比较算法、导出图表。做迁移学习时，可以逐层冻结权重，从任一训练阶段继续。

**跟着做一次 Tg 预测**　预测材料的玻璃化转变温度（Tg）时，加入测试方式能否降低误差？用同一批配方做两轮验证，只改变两列输入。

**[▶ 观看 59 秒操作演示（MP4）](https://github.com/YueQiandesedianzi/ML-Bench/raw/refs/heads/main/docs/assets/bench-v5-tg.mp4)**　·　[模拟数据 CSV](docs/tutorial/toy-tg.csv)　·　[绘图模板 JSON](docs/tutorial/tg-parity.json)　·　[Lu Jin 等人的 Tg 论文复现实验](docs/tutorial/jin-tg.md)

[快速启动](#快速启动) · [实验树与对比](#实验树与对比) · [多种子消融](#多种子消融) · [Tg 预测实操](#tg-预测实操) · [组合与微调](#组合与微调) · [导入自己的数据](#导入自己的数据) · [正式建模](#正式建模) · [公开 PU 任务](#公开-pu-任务) · [数据与隐私](#数据与隐私) · [测试与开发](#测试与开发)

![独立安装后的工作台。左侧是实验树、提问与笔记，右侧是用模拟数据跑出的特征消融结果。](docs/assets/lab-work.webp)

## 快速启动

**两种安装方式打开同一套工作台**。独立版直接在浏览器使用，插件版在 DeepSeek Harness Web 的主区域使用。建议使用 Python 3.12 或 3.13。

**首次安装**，先克隆仓库并进入项目目录。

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

**准备 Python 环境**。两种启动方式都在仓库根目录执行以下命令。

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

打开终端给出的 Harness 地址，在左侧点 **ML Bench**。此命令临时加载插件，退出后不改宿主的插件列表。想长期保留入口，按[长期安装步骤](plugins/deepseek-lab/README.md#方式二--长期安装到-web-配置)在插件管理器里添加本仓库的 `plugins/deepseek-lab` 目录，之后用 `python lab.py --allow-harness-frame` 配合 Harness Web 启动。两种方式共用 8772 端口，一次启动一种即可。

![实际安装插件后的 DeepSeek Harness Web。左侧导航选中 ML Bench，主区域显示实验树与组合网络的分阶段训练结果。](docs/assets/lab-harness.webp)

### 在分支里问 DeepSeek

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

![分支总览。模拟数据上的 Tg 消融、组合网络续训、回归试跑和表格验证共用同一棵树。](docs/assets/lab-branches.webp)

跨画布可并排查看，但不同单位、任务或验证条件下的误差不宜直接相减。下图中 Tg 目标使用 K，表格目标使用 MPa，组合网络输出无量纲。条件不匹配时，表格保留原值并提示原因。截图中的数据均为模拟示例。

![横向对比。六次运行的来源、误差、输入和划分条件，不可直接对比的列不计算差值。](docs/assets/lab-compare.webp)

**存放与删除**　默认档案为本机用户目录下的 `.ml-bench/default/lab.sqlite3`，未加密。两种安装方式指向同一目录即可接着工作。另开课题可加 `--workspace ~/ml-bench-projects/trial-02`。只可删除末端实验或尚未运行的草稿。确认框列出专属问答、笔记、实验和文件数量。删除只清理该节点的记录与库内附件，保留共享历史、其他分支、导入原件和已下载文件。

**恢复限制**　导入表格的快速验证只保存列位置、配置、文件指纹和汇总指标。原表、文件名、原始列名和逐行预测不写入实验档案。再次验证时须选择内容一致的原表。Tg 论文补充表也需在重新训练前选择。外部导入的起始权重若无法从祖先实验恢复，需重新选择匹配的权重。切换节点前可用「新建分支」保留当前配置。正式项目的建模轮次仍独立管理。

感谢 [Anionex / TreeAI](https://github.com/Anionex/treeAI)。实验树布局和按祖先路径构建对话上下文改编自 [ChatFlow.tsx](https://github.com/Anionex/treeAI/blob/2d04c4ecd43a9fdc8e5b875ed4ff1e6e14b4ce49/src/components/ChatFlow.tsx)。本仓库保留了 [MIT 许可证与版权声明](docs/licenses/TreeAI-MIT.txt)。

## 只使用原有 V5 画布

![V5 积木实验室。中央组合网络，右侧选择或新建积木。](docs/assets/bench-v5-canvas.webp)

想按视频练习数据预览、快速验证或网络组合，可以独立启动原有单页。这里只需要 Python 标准库和浏览器。

```sh
python frontend/server.py 8771
```

保持终端运行，打开 **[V5 积木实验室](http://127.0.0.1:8771/bench-v5)**。也可以从[工作台首页](http://127.0.0.1:8771/)进入。这两个地址指向你自己的电脑。

| 想做什么 | 从哪里开始 | 可以带走什么 |
| --- | --- | --- |
| 预测表格中的一个数值 | 左侧「实验池」→「数据预览」→「导入数据」 | 逐行预测、对比图、绘图模板和原文件 |
| 试一次预训练和微调 | 默认「积木组合」→ 右上角「运行训练」 | 组合方案、分阶段权重和误差曲线 |
| 正式比较多轮模型 | 启动[预检和模块工作区](#正式建模) | 划分协议、每轮指标和对应的 Git 源码版本 |

## Tg 预测实操

[视频中的示例表](docs/tutorial/toy-tg.csv)有 **36 个虚构配方、72 条记录**。每个配方各有一条 DSC 和 DMA 记录。生成数据时人为加入了两种测试方式的差异，用来练习如何设计对照。数值不代表材料实验结果。

### 1. 看分布，找出需要成组留出的记录

在「数据预览」导入仓库里的 `docs/tutorial/toy-tg.csv`，选中 `Tg_K` 看分布。再切到「相关性」，点击矩阵中 `CHS` 与 `Tg_K` 的交叉格。散点会随选择更新。

| 分布 · 检查目标范围和缺失值 | 相关性 · 从矩阵切换到散点 |
| --- | --- |
| ![Tg_K 分布，共 72 行，无缺失值](docs/assets/bench-v5-tg-fields.webp) | ![CHS 与 Tg_K 的 Pearson 相关系数为 0.860](docs/assets/bench-v5-tg-correlation.webp) |

相关系数描述这张表中的关系。要判断模型能否预测新配方，需要把同一配方的两条记录放进同一个验证折。

### 2. 固定分组，只改变输入列

打开「快速验证」，目标选 **Tg_K**，分组选 **group_id**，用 **5 折、岭回归**。先取消勾选 `Test_methods_DSC` 和 `Test_methods_DMA`，点「开始验证」。记下结果，再勾回两列重跑。两轮都保留 `CHS`、`R`、`poly_MW` 和 `step1_temperature`。

![快速验证。左侧指定目标、分组、折数和特征，右侧显示加入测试方式后的折外结果。](docs/assets/bench-v5-tg-validation.webp)

| 模型与输入 | 折外 RMSE ↓ | MAE ↓ | R² ↑ |
| --- | ---: | ---: | ---: |
| 岭回归 · 4 列 | 7.280 K | 6.094 K | 0.886 |
| 岭回归 · 加入测试方式，共 6 列 | **5.475 K** | **4.331 K** | **0.935** |
| 近邻回归 · 同样 6 列 | 6.777 K | 5.338 K | 0.901 |

第一、二行比较**加特征**的效果，第二、三行比较**换模型**的效果。每行记录只在被留出时预测一次，指标合并全部 72 条折外预测计算。用自己的数据时，只有预测前已知测试方式，才能把它当作输入。

### 3. 用同一套样式导出两种模型的结果

保留六列，点「对比绘图」→「指标对比」查看两种模型的误差。切回「预测散点」，点「导入模板」，选择 [tg-parity.json](docs/tutorial/tg-parity.json)。模板会用当前预测重新作图，可在「编辑模板」里改颜色、点大小和坐标标题。

![导出预览。两张散点图使用同一坐标范围，右侧可编辑颜色、点大小和坐标轴单位。](docs/assets/bench-v5-tg-plot.webp)

- 要插入汇报或论文，选「样式」导出 PNG 或 SVG。「保存模板」可复用设置，模板不含数据行。
- 要复算分数，点「对比数据」保存带折号、观测值和两列预测的 CSV。回到数据预览点「下载原文件」可取回输入表。

### 4. 用论文补充表检验同一个问题

Lu Jin 等人在聚氨酯弹性体 Tg 预测中比较了结构、配方、工艺和测试方式。我们用作者的补充表在本地跑了六组梯度提升回归对照。按相同基础输入分组后，**100 次划分中有 90 次，加入测试方式降低了整体 RMSE**。在同一补样训练集上加权后，高 Tg 子集的平均误差下降，整体平均误差反而升高。

[查看论文原值、本地结果和复现命令](docs/tutorial/jin-tg.md) · [打开运行脚本](scripts/jin_tg.py)

这项实验使用作者表中的 33 个候选特征，和上面的网页模拟练习分开运行。仓库只提供方法、代码和汇总指标。需自行取得论文配套的原始工作簿。

## 多种子消融

**只改输入列，比较相同验证样本上的误差。** 在 V5 的「积木组合 → 实验积木」或「实验池」里，把第一块实验积木拖到画布上。画布切换为 Tg 表格回归，保留原来未导出的网络和回归草稿。也可以从左侧「消融实验」直接打开快速对照。使用上方实验树时已启用训练。仅单独启动原 V5 单页时，需要手动启用训练。建议在 Python 3.12 或 3.13 的新虚拟环境中运行。

```sh
python -m pip install -r requirements-tg.txt
python frontend/server.py 8772 --tg-study
```

打开 [V5 消融画布](http://127.0.0.1:8772/bench-v5#tg)。普通只读模式和直接打开 HTML 时可搭建画布、保存及导入计划。训练与导出 Python 代码包需要上面的本机服务。[旧版独立表单](http://127.0.0.1:8772/tg)继续兼容相同的计划文件。

1. **从哪里开始**　用「快速对照」跑 144 次拟合，或选「仅全量基线」保留当前模型、折数及两类首个种子，再从右侧逐一拖入积木。手机上点积木即可。默认的 120 条虚构记录来自 60 组模拟输入，与上面 72 行的 CSV 练习彼此独立。
2. **如何组合**　点击数据划分选择数据来源与 3–10 折。点击回归模型多选岭回归、梯度提升树或随机森林。在右上角查看预设，画布下方会重新估算拟合次数。完整预设训练 1,925 次，上限 4,000 次。

| 可选积木 | 接入后的变化 | 移除后的变化 |
| --- | --- | --- |
| 特征工程 | 给全量输入新增 CHS × R，生成独立的 34 列对照 | 去掉乘积项对照 |
| 特征消融 | 固定 14 列，在训练折内选择前 k 个描述符，还可按组对照或逐列删除 | 只保留全量基线及另行启用的交互项 |
| 多随机种子 | 分别设置划分与树模型种子，所有方案共享相同验证折 | 两组种子各使用第一项 |

3. **如何对比**　在「实验结果」中切换「特征数量」和「分组与删列」。点击图上的点，或用 Tab 聚焦后按回车，即可切换模型和方案，查看对应的 RMSE、R²、MAE。在「同折对照」中查看每次划分、实际输入和各模型种子的分数。
4. **如何回看**　实验树会持久保存每次成功的运行。单独启动 V5 时，「最近实验」在当前标签页保留最近 3 份不同的成功计划及结果。改参数后撤销，或从列表打开同一轮，可直接恢复，无需重新训练。刷新或关闭页面会清空记录，请提前下载报告、SVG 或 CSV。
5. **如何复跑**　「复现清单」导出 `experiment.json`，包含实验计划和运行元数据。顶部保存按钮导出可重新导入的 `plan.json`，不含数据来源或原始表。代码按钮导出锁定数据来源的 Python 代码包，含依赖、训练程序和复核步骤，不含工作簿、逐行预测或权重。

Tg 表格积木和时序网络使用不同的输入，不能直接串接。切换画布不会把模拟回归分数或网络权重带入消融实验。关闭页面或刷新前请先导出计划。

使用[论文原版工作簿](docs/tutorial/jin-tg.md#多种子分组消融)时，先切换数据来源，再选择文件。仅支持该版本的编码表和内置虚构数据。工作簿只交给本机 Python 服务，在内存中处理。此处的实验独立于正式工作区，不创建正式轮次，也不会修改其他画布。

## 组合与微调

回到「积木组合」。内置任务根据过去 24 个时间点预测下一点。右上角点「运行训练」，再选择第 2 阶段，看哪些权重发生了变化。

![第 2 阶段只训练预测头。卷积和 GRU 的权重均未变化，9 个参数更新，验证误差由 0.1589 降至 0.0919。](docs/assets/bench-v5-training.webp)

| 阶段 | 更新范围 | 训练参数 | 阶段末验证 RMSE |
| --- | --- | ---: | ---: |
| 1 · 源序列预训练 | 1D CNN、GRU、预测头 | 473 | 0.1107 |
| 2 · 迁移到目标序列 | 只更新预测头 | 9 | **0.0919** |
| 3 · 局部微调 | GRU、预测头 | 441 | 0.0943 |

**解冻更多层，误差反而升高了。** 第 2、3 阶段用相同的 24 个目标验证窗口。选中第 2 阶段，点「从此阶段继续」，点击剩下的「局部微调」，把学习率从 `0.0005` 改成 `0.0001`，保持 5 轮，再训练得到 **0.0930**。这次仍以第 2 阶段最好。第 1 阶段用另一条序列，分数不能一起排名。

| 独立示例 · 组装一张新卡片 | 从第 2 阶段续训 · 剩余计划从 1 编号 |
| --- | --- |
| ![新建积木，将 1D CNN、ReLU 和 GRU 顺序组合成卷积时序编码器](docs/assets/bench-v5-card.webp) | ![从已有权重继续，冻结 1D CNN，只训练 GRU 和预测头](docs/assets/bench-v5-stage.webp) |
| 点「新建积木」→「搭建组合卡」，按执行顺序加入组件，保存到「我的积木」。 | 点阶段名修改数据、轮数和学习率。也可在表格里直接切换「冻结」与「训练」。 |

- **锁定与替换**　点击两块之间的链条。组合锁用于整组移动和复用，组内仍可单独冻结。选中 GRU 后，「替换此块」会保留前面的卷积层，「替换整组」会换掉整个组合。
- **复用与续训**　「保存组合」只保存结构和通道。改结构或刷新前，请另行导出方案和阶段权重。续训要求积木编号、顺序、类型和宽度匹配。每个新阶段重新初始化优化器。

### 哪些模型可以直接运行

组合页支持顺序串联 1 至 6 个中间层、一个固定的标量预测头，以及最多 6 个训练阶段。浏览器可训练一维卷积、GRU、全连接、ReLU 和 Tanh 组成的网络。「单模型」用于查看网络结构、参数和配置。「试算记录」展示固定示例，当前组合的结果在左侧「训练结果」。

LSTM、Transformer 和自定义算子需导出 Python 模板，在本地安装 PyTorch 并接入实现。通过「新建积木」可登记 Python 算子或导入 JSON。浏览器权重 JSON 与 Python 的 `.pt` 断点不能混用。

## 导入自己的数据

- **格式与容量**　支持 CSV、TSV、XLSX，最多 10 MB、5 万行、200 列、50 万个单元格。Excel 使用第一个可见工作表，公式依赖已有缓存值。
- **字段与划分**　选择数值目标，排除编号、由目标计算的字段和预测时无法取得的信息。同一对象有多行时指定分组列。快速验证支持 3、5、10 折和留一法，最多 2,000 条记录、15 个特征、500 折。
- **比较与导出**　可选岭回归、近邻回归或单隐层 MLP。对比绘图提供预测散点、残差、误差分布、指标对比和逐折曲线。实验池的内置轮次另支持 HTML 报告。

导入表格只用于当前页面的探索和快速验证。它不会替换组合页的模拟时序，也不会写入正式建模轮次。使用自己的时序数据时，请导出 Python 脚本并接入训练集和验证集。

## 正式建模

正式工作区会记录数据版本、划分协议、算法源码和每轮指标。下面用[模拟 PU 拉伸强度数据](workbench/synthetic_pu.py)跑两轮对照。如已启动上面的 V5 服务，先在终端按 `Ctrl+C` 释放 8771 端口。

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

下表中的 `DMA4.csv` 属于另一项 TPU 研究，不能代替 [Lu Jin 等人的 PUE 补充表](docs/tutorial/jin-tg.md)。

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

## 旧版 DeepSeek Harness 项目回放插件

以下是专门用于项目预检和回放的旧插件。要用带分支对话的工作台，请看[新插件安装](#快速启动)。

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
| `plugins/deepseek-workbench/` | DSH 适配及其 Host 路由 |
| `integrations/` | MMS 契约、门禁和冻结验证集成 |
| `scripts/`、`tests/` | 数据准备、验证、制图和回归测试 |

`python frontend/server.py --dump` 可检查六份旧版验证快照的完整性。需要查看历史回放或 MMS 门禁时，可运行 `python frontend/server.py --project tests/fixtures/mms_credit`，打开 [MMS 门禁](http://127.0.0.1:8000/#project)。旧版快照记录聚合结果与配置。

</details>

项目代码采用 [MIT 许可证](LICENSE)。感谢玻尔（Bohrium）提供 Token 支持。
