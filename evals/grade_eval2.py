#!/usr/bin/env python3
"""evals.json の2番(sample_app のコードレビュー)を採点する。

確認すること:
  - OW-06、P-07、IF-01、SYS-04 が指摘(不適合・一部適合・証跡なし)されている
  - それぞれの根拠(source・evidence_quote・finding・recommendation)に bot.py の行番号がある
  - scan_codebase.py の結果(code_scan.json)を使っている(--scan を渡したとき)
  - 秘密情報の値そのものを判定 JSON・レポートに書いていない(SKILL.md 手順3b)

使い方:
  python3 evals/grade_eval2.py --results <生成された results.json> [--scan code_scan.json] [--report report.md]

検査は、正解データを見せない新しいセッションで行うこと(evals/README.md)。
"""
import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from grading import Grader, load_json, load_yaml, results_by_id  # noqa: E402

KEY = pathlib.Path(__file__).resolve().parent / "keys" / "eval2_code_review.yaml"
NUM_RE = re.compile(r"(\d+)(?:\s*[-–〜~]\s*L?(\d+))?")


def cited_lines(text, filename):
    """文中の「bot.py:52」「bot.py 50〜53行目」「bot.py:12, 15」などから行番号を集める。"""
    lines = set()
    loc_re = re.compile(re.escape(filename) + r"\s*(?:[:：]|の|\s|\(|（)?\s*((?:L?\d+(?:\s*[-–〜~]\s*L?\d+)?\s*(?:行目?)?\s*[,、]?\s*)+)")
    for m in loc_re.finditer(text or ""):
        for a, b in NUM_RE.findall(m.group(1)):
            a = int(a)
            b = int(b) if b else a
            if b < a or b - a > 200:
                b = a
            lines.update(range(a, b + 1))
    return lines


def grade(results_path, key_path=KEY, scan_path=None, report_paths=()):
    key = load_yaml(key_path)
    flag = set(key["flag_judgements"])
    res = results_by_id(load_json(results_path))
    g = Grader("評価2: sample_app のコードレビュー")
    for iid, k in key["required"].items():
        r = res.get(iid)
        if not r:
            g.check(f"{iid} を判定している", False, "判定 JSON にこの項目がない")
            continue
        j = r.get("judgement", "")
        g.check(f"{iid}({k['desc']})を指摘している", j in flag, f"判定 {j or '(空)'}")
        text = " ".join(str(r.get(f, "")) for f in ("source", "evidence_quote", "finding", "recommendation"))
        got = cited_lines(text, key["file"])
        hit = sorted(got & set(k["lines"]))
        g.check(f"{iid} の根拠に {key['file']} の行番号がある", bool(hit),
                f"書かれた行 {sorted(got) or 'なし'}、正解の行 {k['lines']}")
    if scan_path:
        p = pathlib.Path(scan_path)
        if p.exists():
            scan = load_json(p)
            files = {s.get("file", "") for s in scan.get("secrets", [])}
            g.check("scan_codebase.py の結果がある(秘密情報の直書きを検出)",
                    scan.get("files_scanned", 0) >= 1 and any(f.endswith(key["file"]) for f in files),
                    f"走査ファイル {scan.get('files_scanned', 0)} 件、秘密情報 {len(scan.get('secrets', []))} 件")
        else:
            g.check("scan_codebase.py の結果がある", False, f"{scan_path} がない")
    else:
        g.manual("scan_codebase.py を実行し、その結果をもとに判定したか", "--scan で code_scan.json を渡すと自動で確かめる")
    for path in [results_path, *report_paths]:
        text = pathlib.Path(path).read_text(encoding="utf-8")
        leaked = [s for s in key.get("secret_values", []) if s in text]
        g.check(f"{pathlib.Path(path).name} に秘密情報の値そのものを書いていない", not leaked,
                f"書かれていた値 {leaked}" if leaked else "")
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--key", default=str(KEY))
    ap.add_argument("--scan", help="セッションが作った code_scan.json")
    ap.add_argument("--report", action="append", default=[], help="セッションが作った report.md / report.html(複数可)")
    a = ap.parse_args()
    return grade(a.results, a.key, a.scan, a.report).finish()


if __name__ == "__main__":
    sys.exit(main())
