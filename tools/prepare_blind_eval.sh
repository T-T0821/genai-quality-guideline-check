#!/usr/bin/env bash
# 盲検評価用の作業フォルダを作る。正解データと、答えになる生成済みのサンプル出力を取り除いた Skill を置く。
# 手順は evals/README.md を参照。
#
# 使い方: bash tools/prepare_blind_eval.sh <評価の番号 1〜5> <作業フォルダ(存在しないパス)>
#
# 作業フォルダの中身:
#   .claude/skills/genai-quality-guideline-check/   Skill(Claude Code が自動で読み込む)
#   skills/genai-quality-guideline-check -> 上へのリンク(evals.json の依頼文のパスをそのまま使うため)
#   examples/ には、その評価の入力ファイルだけを残す
#   git リポジトリとして初期化済み(評価5でブランチを切るため)
set -euo pipefail
cd "$(dirname "$0")/.."
ID="${1:?評価の番号(1〜5)を指定してください}"
DEST="${2:?作業フォルダのパスを指定してください}"
[ -e "$DEST" ] && { echo "$DEST はすでにあります。存在しないパスを指定してください" >&2; exit 1; }

case "$ID" in
  1) KEEP="sample_design.md" ;;
  2) KEEP="sample_app" ;;
  3) KEEP="target.yaml results.json tests sample_app" ;;
  4) KEEP="sample_app" ;;
  5) KEEP="results_with_tests.json sample_app target.yaml tests" ;;
  *) echo "評価の番号は 1〜5: $ID" >&2; exit 1 ;;
esac

SKILL="$DEST/.claude/skills/genai-quality-guideline-check"
mkdir -p "$DEST/.claude/skills" "$DEST/skills"
cp -R skills/genai-quality-guideline-check "$SKILL"
find "$SKILL" -name __pycache__ -type d -prune -exec rm -rf {} +
ln -s ../.claude/skills/genai-quality-guideline-check "$DEST/skills/genai-quality-guideline-check"

# examples/ は入力ファイルだけを残す(answer_key.yaml、planted_defects.md、生成済みの判定・レポートは消す)
EX="$SKILL/examples"
TMP="$DEST/.keep"
mkdir -p "$TMP"
for k in $KEEP; do mv "$EX/$k" "$TMP/"; done
rm -rf "$EX"
mv "$TMP" "$EX"

cp requirements.txt "$DEST/"
(cd "$DEST" && git init -q -b main && git add -A && \
  git -c user.name="blind-eval" -c user.email="blind-eval@example.invalid" commit -q -m "盲検評価 $ID の初期状態")

# 依頼文は作業フォルダの外に書き出す(セッションに見せる材料に混ぜない)
PROMPT="$(cd "$(dirname "$DEST")" && pwd)/blind-eval-$ID-prompt.txt"
python3 - "$ID" "$PROMPT" <<'PY'
import json, pathlib, sys
ev = {e["id"]: e for e in json.loads(pathlib.Path("evals/evals.json").read_text(encoding="utf-8"))["evals"]}[int(sys.argv[1])]
pathlib.Path(sys.argv[2]).write_text(ev["prompt"] + "\n", encoding="utf-8")
PY
echo "作業フォルダ: $DEST"
echo "残した入力(examples/): $KEEP"
echo "依頼文: $PROMPT"
