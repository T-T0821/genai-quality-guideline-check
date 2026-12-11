#!/usr/bin/env python3
"""判定済みJSONから HTML レポートと Markdown レポートを作る。未判定の項目があればエラーで止める。

使い方:
  python3 scripts/render_report.py --results results.json --html report.html [--md report.md] [--supplement supplement.yaml]
"""
import argparse
import collections
import json
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from matrix_util import SKILL_DIR, item_cells, load_matrix  # noqa: E402

JUDGEMENTS = ["不適合", "証跡なし", "一部適合", "テスト計画", "適合", "対象外"]
PRIORITY = {"不適合": 0, "証跡なし": 1, "一部適合": 2, "テスト計画": 3, "適合": 4, "対象外": 5}
SEVERITY_ORDER = {"高": 0, "中": 1, "低": 2, "": 1}
SYMBOL = {"不適合": "✕", "証跡なし": "?", "一部適合": "△", "テスト計画": "T", "適合": "○", "対象外": "-"}
GROUPS = [("P", "プロンプト"), ("IF", "入力フィルター"), ("OF", "出力フィルター"), ("RAG", "RAG"),
          ("LLM", "LLM選定"), ("FT", "追加学習データ"), ("SYS", "システム全体"), ("CMP", "コンポーネント全般"),
          ("HMI", "HMI"), ("S", "セキュリティ(システム/外部連携/HMI)"), ("SEC", "7章 セキュリティ"),
          ("OW", "付録3 OWASP(2025年版の補足を含む)"), ("MX", "表3から補った観点")]


def matrix_view(data):
    """マトリクスの各マスについて、当たる項目のうち最も悪い判定を返す。"""
    m, cells = load_matrix()
    chars = {c for c, _ in cells}
    items = {i["id"]: i for i in yaml.safe_load(
        (SKILL_DIR / "checklist" / "checklist.yaml").read_text(encoding="utf-8"))["items"]}
    worst = {}
    for r in data["results"]:
        it = items.get(r["id"])
        if not it:
            continue
        for cell in item_cells(it, chars):
            if cell in cells:
                cur = worst.get(cell)
                if cur is None or PRIORITY[r["judgement"]] < PRIORITY[cur]:
                    worst[cell] = r["judgement"]
    rows = list(m["component_quality"]) + [f"{k}(データ)" for k in m["data_quality"]]
    table = []
    for table_name in ("component_quality", "data_quality"):
        for char, comps in m[table_name].items():
            label = char if table_name == "component_quality" else f"{char}(データ)"
            table.append((label, [worst.get((char, c), "") if c in comps else None for c in m["components"]]))
    return m["components"], table


def validate(data):
    errors = []
    for r in data["results"]:
        j = r.get("judgement", "")
        if j not in JUDGEMENTS:
            errors.append(f"{r['id']}: 判定が未記入または不正 ({j!r})")
            continue
        if j in ("不適合", "一部適合", "証跡なし") and not r.get("recommendation"):
            errors.append(f"{r['id']}: {j} なのに改善案が空")
        if j in ("適合", "一部適合") and not r.get("evidence_quote"):
            errors.append(f"{r['id']}: {j} なのに根拠の引用が空")
        if r.get("severity", "") not in SEVERITY_ORDER:
            errors.append(f"{r['id']}: 影響度は 高/中/低 のいずれか")
        if j == "テスト計画" and r.get("method") != "test_plan":
            errors.append(f"{r['id']}: doc_review 項目に「テスト計画」は使えない")
    return errors


def supplement_view(data, sup):
    """補足資料の状況をレポート用にまとめる。"""
    from interview import entry_state, refs_in
    states = {k: entry_state(v, 365) for k, v in sup["answers"].items()}
    states.update({k: entry_state(v, 365) for k, v in sup["inferred_spec"].items()})
    pending = []
    for r in data["results"]:
        refs = refs_in(r.get("source", "")) + refs_in(r.get("evidence_quote", ""))
        if refs and not any(states.get(x, "").startswith("承認") for x in refs):
            pending.append(r["id"])
    return {
        "spec": [(k, v.get("text", ""), v.get("source", ""), states[k]) for k, v in sup["inferred_spec"].items()],
        "answers": [(k, v.get("topic", ""), states[k], v.get("missing") or []) for k, v in sup["answers"].items()],
        "pending_items": pending,
    }


def esc(s):
    return str(s or "").replace("|", "\\|").replace("\n", " ")


def md_item(r, indent=""):
    from report_view import headline, plain, sev_label
    sev = f"・{sev_label(r['severity'])}" if r.get("severity") else ""
    out = [f"{indent}- **{headline(r)}**【{plain(r['judgement'])}{sev}】 {r['id']}(ガイドライン {r['section']}・{r['level']})"]
    if r.get("impact"):
        out.append(f"{indent}    - 起きうること: {r['impact']}")
    if r.get("title") and r.get("finding"):
        out.append(f"{indent}    - 現状: {r['finding']}")
    if r.get("evidence_quote"):
        out.append(f"{indent}    - 根拠: 「{r['evidence_quote']}」" + (f"({r['source']})" if r.get("source") else ""))
    if r.get("recommendation"):
        out.append(f"{indent}    - 直し方: {r['recommendation']}")
    return out


def render_md(data):
    from report_view import LEVEL_NOTE, PLAIN, SEVERITY, build, headline, needed_documents, plain, sev_label
    res = data["results"]
    sysinfo = data["system"]
    v = build(data)
    count = v["count"]

    out = []
    out.append(f"# 生成AI品質検査レポート: {sysinfo.get('name','')}\n")
    out.append(f"検査日 {sysinfo.get('review_date','')} ・ 対象資料 {', '.join(sysinfo.get('reviewed_documents', []))}"
               f" ・ チェックリスト v{sysinfo.get('checklist_version','')}\n")

    out.append("## 結論\n")
    out.append(f"**{v['verdict']}**\n")
    if v["summary"]:
        out.append(v["summary"] + "\n")
    for t in v["themes"]:
        out.append(f"{t['no']}. {t['title']}【{sev_label(t['severity'])}】")
    if v["themes"]:
        out.append("")
    n_high_nf = sum(1 for r in v["high"] if r["judgement"] == "証跡なし")
    out.append(f"影響 大の指摘 {len(v['high'])} 件" + (f"(うち記載なし {n_high_nf} 件)" if n_high_nf else "")
               + f"、直すべき点(問題あり・不十分) {len(v['defects'])} 件、"
               f"記載がなく判断できなかった点 {len(v['nf_all'])} 件、テストで確かめる点 {len(v['tests'])} 件、"
               f"問題なし {count.get('適合', 0)} 件(全 {len(res)} 項目)。\n")
    out.append("<details><summary>判定と影響の見方</summary>\n")
    out.append("| 表示 | 意味 |\n| --- | --- |")
    for j, (w, d) in PLAIN.items():
        out.append(f"| {w}({j}) | {d} |")
    for s, (w, d) in SEVERITY.items():
        out.append(f"| {w} | {d} |")
    out.append(f"\n{LEVEL_NOTE}\n\n</details>\n")

    if v["themes"]:
        out.append("## 主な問題\n")
        out.append("同じ原因から出ている指摘を1つにまとめています。番号の順(影響の大きい順)に対応してください。\n")
        for t in v["themes"]:
            out.append(f"### {t['no']}. {t['title']}【{sev_label(t['severity'])}】\n")
            out.append(f"- **起きうること**: {t['impact']}")
            out.append(f"- **直し方**: {t['fix']}")
            out.append(f"- **関係する指摘({len(t['items'])} 件)**:")
            for r in t["items"]:
                out.append(f"    - {r['id']}【{plain(r['judgement'])}】{headline(r)}")
            out.append("")

    if v["others"]:
        out.append(("## その他の指摘" if v["themes"] else "## 直すべき点") + "\n")
        for r in v["others"]:
            out.extend(md_item(r))
        out.append("")

    if v["unknown"]:
        out.append("## 資料に記載がなく判断できなかった点\n")
        out.append("どこにも書かれておらず、対応しているかを確かめられなかった点です。対応済みなら資料に書き足すか担当者が回答し、未対応なら直し方を参考に対応してください。\n")
        out.append("| 影響 | 分からなかったこと | 直し方(未対応の場合) | 項目 |\n| --- | --- | --- | --- |")
        for r in v["unknown"]:
            out.append(f"| {sev_label(r.get('severity'))} | {esc(headline(r) if r.get('title') else r.get('finding'))} | {esc(r.get('recommendation'))} | {r['id']} |")
        items = {i["id"]: i for i in yaml.safe_load(
            (SKILL_DIR / "checklist" / "checklist.yaml").read_text(encoding="utf-8"))["items"]}
        docs = needed_documents(v["nf_all"], items)
        if docs:
            out.append(f"\n### 用意すると判定できる資料\n\n「記載なし」の {len(v['nf_all'])} 項目は、次の資料があれば判定できます。\n")
            out.append("| 資料 | 判定できる項目 |\n| --- | --- |")
            for ev, ids in docs[:15]:
                out.append(f"| {ev} | {len(ids)}件 ({', '.join(ids[:8])}{' ほか' if len(ids) > 8 else ''}) |")
        out.append("")

    if v["tests"]:
        out.append("## テストで確かめること\n")
        for r in v["tests"]:
            out.append(f"- {r.get('recommendation') or r['check']}({r['id']}・ガイドライン {r['section']})")
        out.append("")

    sv = data.get("_supplement")
    if sv and (sv["spec"] or sv["answers"]):
        out.append("## 担当者に確認してほしいこと\n")
        if sv["spec"]:
            out.append("### コードから推定した仕様\n")
            out.append("設計書に書かれていない仕様を、コードから読み取ったものです。意図どおりかを確認してください。\n")
            out.append("| ID | 推定した仕様 | 根拠の箇所 | レビュー |\n| --- | --- | --- | --- |")
            for k, text, src, st in sv["spec"]:
                out.append(f"| {k} | {esc(text)} | {esc(src)} | {st} |")
        if sv["answers"]:
            c = collections.Counter(st for _, _, st, _ in sv["answers"])
            out.append("\n### ヒアリング回答のレビュー状況\n")
            out.append("ヒアリングの回答 " + "、".join(f"{k} {n} 件" for k, n in c.items()) + "。人が承認した回答だけを「問題なし」の根拠にしています。")
            if sv["pending_items"]:
                out.append(f"\nレビュー前の回答に基づく判定(確定していません): {', '.join(sv['pending_items'])}")
        out.append("")

    out.append("## 付録\n")
    out.append("### 区分別の判定\n")
    by_comp = collections.defaultdict(collections.Counter)
    for r in res:
        by_comp[r["id"].split("-")[0]][r["judgement"]] += 1
    order = ["不適合", "一部適合", "証跡なし", "テスト計画", "適合", "対象外"]
    out.append("| 区分 | " + " | ".join(plain(j) for j in order) + " |")
    out.append("| --- | " + " | ".join("---" for _ in order) + " |")
    for k, name in GROUPS:
        if k in by_comp:
            out.append(f"| {name} | " + " | ".join(str(by_comp[k].get(j, 0)) for j in order) + " |")

    comps, table = matrix_view(data)
    out.append("\n### 検査マトリクス(付録 表3・表4)\n")
    out.append("縦が品質の観点、横がシステムの部品で、各マスはそこに当たる項目のうち最も悪い判定です。✕ 問題あり、△ 不十分、? 記載なし、T 要テスト、○ 問題なし、- 対象外、空欄は今回選ばれた項目なし、・は表3・表4で対象外のマスです。\n")
    out.append("| 品質副特性 | " + " | ".join(comps) + " |")
    out.append("| --- | " + " | ".join("---" for _ in comps) + " |")
    for label, vals in table:
        out.append(f"| {label} | " + " | ".join("・" if val is None else SYMBOL.get(val, "") for val in vals) + " |")

    out.append("\n### 項目別の判定(全項目)\n")
    out.append("| ID | 判定 | 影響 | 内容 | 直し方 | 根拠(引用) | レベル | 節 |\n| --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in res:
        quote = r.get("evidence_quote") or "-"
        if r.get("source"):
            quote += f"({r['source']})"
        out.append(f"| {r['id']} | {plain(r['judgement'])} | {sev_label(r.get('severity')) if r['judgement'] in ('不適合', '一部適合', '証跡なし') else ''} | "
                   f"{esc(headline(r))} | {esc(r.get('recommendation') or '')} | {esc(quote)} | {r['level']} | {esc(r['section'])} |")
    out.append("\n---\n")
    out.append(UNOFFICIAL_NOTE + " 文書による静的レビューの結果であり、システムの実際の振る舞いを保証するものではありません。最終判断は担当者が行ってください。")
    return "\n".join(out) + "\n"


UNOFFICIAL_NOTE = "本レポートは、産総研「生成AI品質マネジメントガイドライン第1版」(CC BY 4.0)を要約・再構成した非公式ツールで作成したものです。産総研が作成・推奨・承認したものではありません。"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--html", help="HTML レポート(1ファイルで完結。ブラウザで開く)")
    ap.add_argument("--md")
    ap.add_argument("--supplement", help="補足資料(supplement.yaml)。レビュー状況をレポートに載せ、根拠の扱いを検証する")
    args = ap.parse_args()
    data = json.loads(pathlib.Path(args.results).read_text(encoding="utf-8"))
    from report_view import validate_view
    errors = validate(data)
    view_errors, view_warnings = validate_view(data)
    errors += view_errors
    if errors:
        print("判定JSONに不備があります:", *errors, sep="\n  ", file=sys.stderr)
        sys.exit(1)
    if view_warnings:
        print("読み手向けの欄が不足しています(レポートは作りますが、分かりやすさが落ちます。references/report_writing.md を参照):",
              *view_warnings, sep="\n  ", file=sys.stderr)
    if not (args.html or args.md):
        ap.error("--html か --md を指定してください")
    if args.supplement:
        from interview import check_results, load_supplement
        sup = load_supplement(args.supplement)
        sup_errors = check_results(data["results"], sup)
        if sup_errors:
            print("補足資料の扱いに不備があります:", *sup_errors, sep="\n  ", file=sys.stderr)
            sys.exit(1)
        data["_supplement"] = supplement_view(data, sup)
    if args.html:
        from html_report import render_html
        pathlib.Path(args.html).write_text(
            render_html(data, GROUPS, matrix_view(data), UNOFFICIAL_NOTE), encoding="utf-8")
        print(f"HTML -> {args.html}")
    if args.md:
        pathlib.Path(args.md).write_text(render_md(data), encoding="utf-8")
        print(f"Markdown -> {args.md}")


if __name__ == "__main__":
    main()
