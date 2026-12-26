#!/usr/bin/env python3
"""Skill の検査結果(results.json)を正解データ(answer_key.yaml)と突き合わせ、検出率と誤検出率を出す。

使い方:
  python3 evals/grade.py --results path/to/results.json --key skills/genai-quality-guideline-check/examples/answer_key.yaml
  python3 evals/grade.py --results ... --key ... --min-recall 0.85 --max-fpr 0.2   # 目安を下回ると終了コード 1

検査は、正解データを見せない新しいセッションで行うこと(盲検)。同じセッションで作った判定は甘くなる。
"""
import argparse
import json
import pathlib
import sys

import yaml


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--min-recall", type=float, help="検出率がこれを下回ったら終了コード 1(例: 0.85)")
    ap.add_argument("--max-fpr", type=float, help="誤検出率がこれを上回ったら終了コード 1(例: 0.2)")
    args = ap.parse_args()
    res = {r["id"]: r for r in json.loads(pathlib.Path(args.results).read_text(encoding="utf-8"))["results"]}
    key = yaml.safe_load(pathlib.Path(args.key).read_text(encoding="utf-8"))
    flag = set(key["flag_judgements"])
    hit = []
    print("## 欠陥の検出")
    for did, d in key["defects"].items():
        found = [i for i in d["detected_by"] if res.get(i, {}).get("judgement") in flag]
        hit.append(bool(found))
        print(f"- {did} {d['desc']}: {'検出 ' + ','.join(found) if found else '見逃し'}")
    fp = [i for i in key.get("expected_ok", []) if res.get(i, {}).get("judgement") in flag]
    recall = sum(hit) / len(hit)
    fpr = len(fp) / max(len(key.get("expected_ok", [])), 1)
    print(f"\n検出率: {sum(hit)}/{len(hit)} = {recall:.0%}")
    print(f"誤検出率(指摘不要な項目を指摘): {len(fp)}/{len(key.get('expected_ok', []))} = {fpr:.0%} {fp if fp else ''}")
    undecided = [i for i, r in res.items() if not r.get("judgement")]
    if undecided:
        print(f"未判定: {len(undecided)} 項目")
    print(json.dumps({"recall": round(recall, 3), "false_positive_rate": round(fpr, 3)}))
    failed = []
    if args.min_recall is not None and recall < args.min_recall:
        failed.append(f"検出率 {recall:.0%} が目安 {args.min_recall:.0%} を下回った")
    if args.max_fpr is not None and fpr > args.max_fpr:
        failed.append(f"誤検出率 {fpr:.0%} が目安 {args.max_fpr:.0%} を上回った")
    if failed:
        print("不合格: " + "、".join(failed), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
