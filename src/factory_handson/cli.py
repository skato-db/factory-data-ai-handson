"""合成データを作るコマンド。

python -m factory_handson.cli data --out build/synth [--scale 0.5]
"""

from __future__ import annotations

import argparse
import json

from factory_handson import synth


def main(argv: list[str] | None = None) -> None:
    a = argparse.ArgumentParser(prog="factory_handson")
    sub = a.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("data", help="検査データの CSV を作る（出力先は毎回作り直す）")
    d.add_argument("--out", default="build/synth")
    d.add_argument("--scale", type=float, default=synth.Config.scale)
    d.add_argument("--seed", type=int, default=synth.Config.seed)
    args = a.parse_args(argv)
    if args.cmd == "data":
        m = synth.generate(args.out, synth.Config(seed=args.seed, scale=args.scale))
        print(json.dumps(m["rows"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
