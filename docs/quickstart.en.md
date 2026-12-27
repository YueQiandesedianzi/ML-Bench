# ML-Bench · Visual machine learning workbench

[中文首页](../README.md) · [Canvas gallery](canvases.md) · [Experiment tree](workspace.md) · [Reproducible runs](modeling.md)

Fork a baseline, change one thing and compare runs on the same split. ML-Bench keeps settings, metrics and notes on each branch. The interface and detailed guides are in Chinese. The labels below match the controls in the app.

![Compare runs and inspect the split, input features and validation metrics](assets/lab-compare.webp)

## Run locally

Use Python 3.12 or 3.13. No API key is required for local experiments.

```sh
git clone https://github.com/YueQiandesedianzi/ML-Bench.git
cd ML-Bench
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in Windows PowerShell.

```sh
python -m pip install -r requirements-tg.txt
python lab.py
```

Open [the lab](http://127.0.0.1:8772/lab). With DeepSeek Harness already installed, replace the last command with `python lab.py --harness` and open **ML Bench** in Harness Web. See the [plugin guide](../plugins/deepseek-lab/README.md) for persistent installation.

## Compare two runs

1. Open **数据与验证** and choose **导入数据**. Select [toy-tg.csv](tutorial/toy-tg.csv). It contains two simulated measurements for each of 36 fictional formulations.
2. In **快速验证**, select `Tg_K` as the target and `group_id` as the grouping column. Choose five folds and ridge regression (**岭回归**). Grouping keeps repeat measurements together.
3. Deselect `Test_methods_DSC` and `Test_methods_DMA`. Keep the other four features. Click **开始验证**. The out-of-fold RMSE should be about 7.28 K.
4. Create a branch with **新建分支**. Include both measurement method columns and run again. The RMSE should fall to about 5.48 K. The synthetic generator deliberately includes a method effect.
5. Open **分支总览**, select the two results, then choose **横向对比**. Download predictions before switching away from the imported table. The experiment tree stores metrics and configuration, but does not archive those prediction rows.

## Choose a canvas

| Canvas | What runs here |
| --- | --- |
| 数据与验证 | Explore CSV, TSV or XLSX data and run quick regression checks with optional groups. Export plots, templates and predictions. |
| 回归试跑 | Replay precomputed examples covering 12 regressors and seven optional transformations. |
| Tg 消融 | Run feature ablations across seeds using a built-in synthetic dataset or the supported supplementary workbook. This exercise uses a different dataset from the CSV above. |
| 积木组合 | Train convolutional, GRU and dense blocks on synthetic sequences, freeze layers and resume from a stage. Export LSTM and Transformer recipes to Python for training. |
| 单模型设计 | Inspect 16 network designs and save drafts. The example curves are fixed previews. |

For versioned datasets, frozen splits, custom scikit-learn modules, classification and regression model export, use the separate [project workflow](modeling.md).

## Local data and optional AI

The default local archive at `~/.ml-bench/default/lab.sqlite3` is unencrypted. Local explanations use built-in rules. For optional online replies, supply `ML_BENCH_API_KEY` through your environment and launch with `--ai deepseek`. After confirmation the provider receives your question, up to 12 recent exchanges on the current path and any summary you attach. API usage may incur charges.

[Privacy checks](../PRIVACY.md) · [Contributing](../CONTRIBUTING.md) · [MIT license](../LICENSE)
