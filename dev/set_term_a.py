"""区分 A の名前（いまは「その場で読む」）を、01章の図と本文でまとめて替える（開発者向け）。

使い方: python3 dev/set_term_a.py <新しい名前>
- 図：docs/diagrams/style.css の --term-a を替える（図の HTML は <span class="term-a"> で参照する）
- 本文：notebooks/01_extraction_overview.ipynb の今の名前を、新しい名前に替える
そのあと dev/render_diagrams.sh で図を作り直す。
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSS = ROOT / "docs/diagrams/style.css"
NOTEBOOK = ROOT / "notebooks/01_extraction_overview.ipynb"
PATTERN = re.compile(r'--term-a: "([^"]+)";')


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        sys.exit("使い方: python3 dev/set_term_a.py <新しい名前>")
    new = sys.argv[1].strip()
    css = CSS.read_text(encoding="utf-8")
    m = PATTERN.search(css)
    if not m:
        sys.exit(f"{CSS} に --term-a がありません")
    old = m.group(1)
    CSS.write_text(PATTERN.sub(f'--term-a: "{new}";', css), encoding="utf-8")
    nb = NOTEBOOK.read_text(encoding="utf-8")
    n = nb.count(old)
    NOTEBOOK.write_text(nb.replace(old, new), encoding="utf-8")
    print(f"「{old}」→「{new}」：図（style.css）と本文 {n} か所")


if __name__ == "__main__":
    main()
