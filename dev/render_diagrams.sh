#!/usr/bin/env bash
# docs/diagrams/*.html の図を PNG にして notebooks/images に置く（開発者向け）。
# Databricks のノートブックの Markdown は Mermaid を描かないため、HTML で描いた図を画像にして埋め込む。
# 画像の高さは、各 HTML の <meta name="height" content="..."> で決める。
# 書体は BIZ UDPゴシック（SIL Open Font License）。build/fonts に取ってくる（コミットしない）。
# 1つだけ作り直すとき：dev/render_diagrams.sh docs/diagrams/00_subject.html
set -euo pipefail
cd "$(dirname "$0")/.."
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
out=notebooks/images
mkdir -p "$out"

# 書体とライセンスの文を取ってくる（あれば取らない）。src/factory_handson/docs.py の fetch_fonts と同じ置き場
font_base=https://github.com/google/fonts/raw/main/ofl
for rel in bizudpgothic/BIZUDPGothic-Regular.ttf bizudpgothic/BIZUDPGothic-Bold.ttf bizudpgothic/OFL.txt; do
  dst=build/fonts/$rel
  if [ ! -s "$dst" ]; then
    mkdir -p "$(dirname "$dst")"
    curl -fsSL "$font_base/$rel" -o "$dst"
  fi
done

files=("$@")
[ ${#files[@]} -eq 0 ] && files=(docs/diagrams/*.html)
for f in "${files[@]}"; do
  name=$(basename "$f" .html)
  h=$(sed -n 's/.*<meta name="height" content="\([0-9]*\)".*/\1/p' "$f")
  # --virtual-time-budget：書体を読み込んでから撮る
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 \
    --allow-file-access-from-files --virtual-time-budget=3000 \
    --window-size=1400,"${h:-900}" --screenshot="$PWD/$out/$name.png" "file://$PWD/$f" >/dev/null 2>&1
  echo "-> $out/$name.png"
done
