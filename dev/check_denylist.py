"""リポジトリに、元のデータの名前（表・列・社名など）やデータファイルが入らないように検査する。

禁止語の一覧はリポジトリの外に置く（一覧そのものが元の名前を含むため）。置き場所：

  1. 環境変数 FACTORY_HANDSON_DENYLIST に書いたパス
  2. なければ ~/.config/factory-data-ai-handson/denylist.txt

一覧の書き方（1行に1つ）：

  # で始まる行と空行は読み飛ばす
  ABC_TABLE        … 語。大文字・小文字を区別しない。英数字の語は、前後が英数字でないときだけ当てる
  re:\\bXYZ\\d{3}\\b … 正規表現（大文字・小文字を区別しない）

一覧がないときは失敗する（検査せずに通すことはしない）。見つかった語は、先頭の2文字だけを表示する。

使い方：
  python3 dev/check_denylist.py --staged          # pre-commit：ステージした内容とファイル名
  python3 dev/check_denylist.py --message FILE    # commit-msg：コミットのメッセージ
  python3 dev/check_denylist.py --all [--log REV] # pre-push：追跡しているすべてのファイルと、コミットのメッセージ
  python3 dev/check_denylist.py --paths A B ...   # 指定したファイル（作業ツリーの内容）
"""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess
import sys

DEFAULT = pathlib.Path.home() / ".config" / "factory-data-ai-handson" / "denylist.txt"

#: コミットしないデータファイルの拡張子（.gitignore を git add -f で越えたときの備え）
DATA_SUFFIXES = {
    ".csv", ".tsv", ".txt.gz", ".gz", ".zip", ".7z", ".tar", ".tgz", ".parquet", ".orc", ".avro",
    ".feather", ".arrow", ".xlsx", ".xls", ".xlsm", ".mdb", ".accdb", ".db", ".sqlite", ".bak", ".dump",
    ".pkl", ".h5", ".mf4", ".mdf", ".dat",
}  # fmt: skip


def denylist_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("FACTORY_HANDSON_DENYLIST") or DEFAULT).expanduser()


def load_patterns(path: pathlib.Path) -> list[re.Pattern]:
    pats = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("re:"):
            pats.append(re.compile(line[3:], re.IGNORECASE))
        elif re.fullmatch(r"[0-9A-Za-z_\-]+", line):
            pats.append(re.compile(rf"(?<![0-9A-Za-z]){re.escape(line)}(?![0-9A-Za-z])", re.IGNORECASE))
        else:
            pats.append(re.compile(re.escape(line), re.IGNORECASE))
    return pats


def mask(s: str) -> str:
    return s[:2] + "*" * max(len(s) - 2, 1)


def scan_text(name: str, text: str, pats: list[re.Pattern]) -> list[str]:
    hits = []
    for no, line in enumerate(text.splitlines(), 1):
        for p in pats:
            m = p.search(line)
            if m:
                hits.append(f"{name}:{no}: 禁止語「{mask(m.group(0))}」")
    return hits


def is_data_file(path: str) -> bool:
    p = path.lower()
    return any(p.endswith(s) for s in DATA_SUFFIXES)


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def _decode(b: bytes) -> str | None:
    if b"\0" in b[:8000]:
        return None  # バイナリは中身を見ない（ファイル名とデータの拡張子だけを見る）
    return b.decode("utf-8", errors="replace")


def check_files(files: list[tuple[str, bytes]], pats: list[re.Pattern]) -> list[str]:
    hits = []
    for path, blob in files:
        hits += scan_text(f"(ファイル名) {path}", path, pats)
        if is_data_file(path):
            hits.append(f"{path}: データファイルはコミットしない（拡張子）")
        text = _decode(blob)
        if text is not None:
            hits += scan_text(path, text, pats)
    return hits


def staged_files() -> list[tuple[str, bytes]]:
    names = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
    return [(n, _git("show", f":{n}")) for n in names if n]


def tracked_files() -> list[tuple[str, bytes]]:
    names = _git("ls-files", "-z").decode().split("\0")
    return [(n, pathlib.Path(n).read_bytes()) for n in names if n and pathlib.Path(n).is_file()]


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser()
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--all", action="store_true")
    g.add_argument("--message")
    g.add_argument("--paths", nargs="+")
    a.add_argument(
        "--log",
        help="--all と一緒に：このリビジョンの範囲のコミットのメッセージも見る（例 origin/main..HEAD）",
    )
    args = a.parse_args(argv)

    path = denylist_path()
    if not path.is_file():
        print(
            f"[denylist] 禁止語の一覧がありません: {path}\n"
            "  CONTRIBUTING.md の「実データを入れないための仕組み」に沿って置いてください（リポジトリの外）。",
            file=sys.stderr,
        )
        return 2
    pats = load_patterns(path)
    if not pats:
        print(f"[denylist] 一覧が空です: {path}", file=sys.stderr)
        return 2

    if args.staged:
        hits = check_files(staged_files(), pats)
    elif args.all:
        hits = check_files(tracked_files(), pats)
        if args.log:
            hits += scan_text("(コミットのメッセージ)", _git("log", "--format=%B", args.log).decode(), pats)
    elif args.message:
        hits = scan_text(
            "(コミットのメッセージ)", pathlib.Path(args.message).read_text(encoding="utf-8"), pats
        )
    else:
        hits = check_files([(p, pathlib.Path(p).read_bytes()) for p in args.paths], pats)

    if hits:
        print("[denylist] 元のデータの名前、またはデータファイルが見つかりました：", file=sys.stderr)
        for h in hits:
            print("  " + h, file=sys.stderr)
        return 1
    print(f"[denylist] OK（{len(pats)} 語）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
