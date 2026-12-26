#!/usr/bin/env bash
# examples/ のレポートとコード走査結果を、いまのスクリプトで作り直す。
# CI では、このあと `git diff --exit-code` で、コミットされたサンプルとずれていないかを確かめる。
# スクリプトを直したらこれを実行し、変わったサンプルも一緒にコミットする。
#
# 対象外: 日付が入るもの(tasks.md / tasks.html / review_sheet / plan.md / progress.md)と、
# 乱数を使う模擬ボットに対する動的テストの結果(test_results*.json)。
#
# 使い方: bash tools/regen_examples.sh
set -euo pipefail
cd "$(dirname "$0")/.."
S=skills/genai-quality-guideline-check
E=$S/examples

python3 $S/scripts/render_report.py --results $E/results.json --html $E/report.html --md $E/report.md
python3 $S/scripts/render_report.py --results $E/results_with_tests.json --html $E/report_with_tests.html --md $E/report_with_tests.md
python3 $S/scripts/render_report.py --results $E/workspace/results.json --supplement $E/workspace/supplement.yaml \
  --html $E/workspace/report.html --md $E/workspace/report.md
python3 $S/scripts/render_report.py --results $E/remediation/results.json \
  --html $E/remediation/report.html --md $E/remediation/report.md 2>/dev/null

# コード走査: root は実行環境の絶対パスになるので、サンプルではリポジトリからの相対パスに戻す
python3 $S/scripts/scan_codebase.py --root $E/sample_app --out $E/code_scan.json --md $E/code_scan.md >/dev/null
python3 - "$E/code_scan.json" "$E/sample_app" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
d = json.loads(p.read_text(encoding="utf-8"))
d["root"] = sys.argv[2]
p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
PY
echo "examples/ を作り直しました。git diff で差分を確認してください。"
