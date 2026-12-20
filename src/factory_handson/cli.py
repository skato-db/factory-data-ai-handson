"""合成データを手元で作るコマンド（小さい規模。TB 級は Databricks で synth_spark.write_spark を使う）。

python -m factory_handson.cli data --out build/synth [--size s] [--format csv]
python -m factory_handson.cli estimate   # 規模ごとの行数と大きさの目安
python -m factory_handson.cli docs --out docs/pdf   # 03章・06章の文書の PDF（plutoprint が要る）
"""

from __future__ import annotations

import argparse
import json

from factory_handson import synth


def main(argv: list[str] | None = None) -> None:
    a = argparse.ArgumentParser(prog="factory_handson")
    sub = a.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("data", help="検査データを作る（出力先は毎回作り直す）")
    d.add_argument("--out", default="build/synth")
    d.add_argument("--size", default="s", choices=sorted(synth.PRESETS))
    d.add_argument("--format", default="csv", choices=synth.FORMATS)
    d.add_argument("--seed", type=int, default=synth.Config.seed)
    sub.add_parser("estimate", help="規模ごとの行数と、CSV の大きさの目安")
    p = sub.add_parser(
        "docs", help="文書の PDF を作る（検査規格書・検査機の校正記録・不具合報告書・4M 変更連絡書）"
    )
    p.add_argument("--out", default="docs/pdf")
    args = a.parse_args(argv)
    if args.cmd == "data":
        m = synth.generate(args.out, synth.config_from(args.size, seed=args.seed), fmt=args.format)
        print(json.dumps(m["rows"], ensure_ascii=False, indent=2))
    elif args.cmd == "docs":
        from factory_handson import docs

        print("\n".join(docs.write_docs(args.out)))
    else:
        print(json.dumps({k: synth.estimate(c) for k, c in synth.PRESETS.items()}, indent=2))


if __name__ == "__main__":
    main()
