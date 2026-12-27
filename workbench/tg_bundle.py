"""Same runnable, data-free experiment package for the UI and the CLI."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from . import tg_report, tg_study
else:  # The download keeps the three Python modules together.
    import tg_report
    import tg_study

HERE = Path(__file__).resolve().parent
REQUIRES = ("numpy==2.3.5\nscipy==1.16.3\nscikit-learn==1.7.2\n"
            "joblib==1.5.2\nthreadpoolctl==3.5.0\nopenpyxl==3.1.5\net_xmlfile==2.0.0\n")
USAGE = """# ML Bench · Tg 消融实验

建议使用 Python 3.12 或 3.13 的新虚拟环境，在解压后的文件夹中执行以下命令。

```sh
python -m pip install -r requirements.txt
{command}
```

本包的数据源为 **{source}**。数据、逐行真值和模型权重均未打包。
{note}

程序先在内存中逐行复核折外预测，再生成 runs 下的独立结果目录。
报告与图表见 report.html 和 ablation.svg，配对差值见 paired.csv。
scores.json 保留每个模型种子的分数。folds.json 含各折行号与实际列索引，请留在本地。
需要额外保存逐行真值及预测时加 --save-oof。重复运行请换 --out 目录，已有结果不会覆盖。
可加 --jobs 3 并行，或 --check 只核验计划、数据来源与拟合次数。

按 22 列结构和配方精确分组，所有方案共用划分。固定 14 列并按训练折的 F 值选取前 k 个结构描述符。
K19 与 M2 相同。D0 等表示从 M2 删除以零为起点的指定列，不含派生项。M2+cross 单独加入 CHS × R。
每个划分先对模型种子取均值，再统计划分之间的均值与样本标准差。高温区为 Tg > 273.15 K。
比较结果仅用于探索，不能用同一轮验证结果选择方案再声称已通过独立测试。
方法来源 https://doi.org/10.1016/j.cej.2026.181677
"""


def encode(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


def archive(items):
    """Only package caller-selected files. Stable timestamps allow byte comparison."""
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        for name, data in sorted(items.items()):
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return stream.getvalue()


def package(plan, source):
    plan = tg_study.validate(plan)
    if source not in ("demo", "paper"):
        raise ValueError("请选择模拟数据或论文原表。")
    paper = source == "paper"
    readme = USAGE.format(
        command="python run.py" + (" --input Supporting-Dataset.xlsx" if paper else ""),
        source="论文作者原始补充表" if paper else "虚构的双测试方式样本",
        note=("请自行获取原版工作簿，放在本目录，勿另存。只使用 121 条原始记录，不使用 9 条补样。"
              if paper else "生成 120 条模拟记录用于验证流程，数值没有实验含义。"),
    )
    return archive({
        "run.py": Path(__file__).read_bytes(),
        "tg_study.py": (HERE / "tg_study.py").read_bytes(),
        "tg_report.py": (HERE / "tg_report.py").read_bytes(),
        "requirements.txt": REQUIRES, "plan.json": encode(plan),
        "source.txt": source, "README.md": readme,
    })


def save(result, root, keep_oof):
    """Materialize verified results only. No caller-supplied file names."""
    files = tg_report.files(result)
    for k in ("meta", "scores", "folds", "plan"):
        files[k + ".json"] = encode(result[k])
    if keep_oof:
        buf = StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow(("model", "variant", "split_seed", "model_seed", "index", "fold", "Tg", "prediction"))
        writer.writerows(result["oof"])
        files["oof.csv"] = buf.getvalue().encode()
    files["checksums.json"] = encode({k: sha256(v).hexdigest() for k, v in files.items()})
    target = root / sha256(files["meta.json"] + files["plan.json"]).hexdigest()[:16]
    target.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (target / name).write_bytes(data)
    return target


def main():
    parser = argparse.ArgumentParser(description="ML Bench · Tg 特征消融与多种子比较")
    data = parser.add_mutually_exclusive_group()
    data.add_argument("--demo", action="store_true")
    data.add_argument("--input", type=Path, help="作者原始补充表")
    parser.add_argument("--plan", type=Path, help="已导出的 plan.json")
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--save-oof", action="store_true", help="另存逐行预测，仅限本地")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args()
    try:
        filename = args.plan
        if not __package__:
            # An exported experiment must never fall back to a different data source.
            source = (HERE / "source.txt").read_text(encoding="utf-8").strip()
            if source != ("paper" if args.input else "demo"):
                parser.error("数据来源不匹配。论文实验需 --input 原版工作簿，模拟实验不接受外部文件。")
            filename = filename or HERE / "plan.json"
        elif not args.input and not args.demo:
            parser.error("请指定 --demo 或 --input。")
        plan = (json.loads(filename.read_text(encoding="utf-8-sig")) if filename
                else tg_study.default_plan())
        fits = tg_study.estimate(plan)
        workbook = args.input.read_bytes() if args.input else None
        if workbook is not None and sha256(workbook).hexdigest() != tg_study.EXPECTED:
            raise ValueError("请提供未另存的论文原始工作簿。")
        print("论文补充表" if args.input else "模拟数据", "· 计划拟合", fits, "次", flush=True)
        if args.check:
            return
        result = tg_study.run(plan, workbook, jobs=args.jobs)
        tg_study.verify(result, workbook)
        target = save(result, args.out, args.save_oof)
        print("逐行复核通过，报告位于", target / "report.html")
    except FileExistsError:
        parser.error("结果目录已存在，使用 --out 指定新的目录。")
    except (ValueError, OSError, ImportError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
