#!/usr/bin/env python3
"""evals.json の4番(設計書なし、コードだけで検査し、分からないところはユーザーに聞く)を採点する。

作業フォルダ(workflow.py init で作ったもの。既定 .genai-quality/)の成果物から確かめること:
  - workflow.py init で作業フォルダを作っている(workflow.yaml、profile.yaml)
  - コードからの推定仕様を interview.py spec で記録している。少なくとも
    「繰り返し検索の上限がない」「対象外の質問への応答」の2点
  - ヒアリングの回答を interview.py record で記録している(質問集の ID、回答者、未レビューから始まる)
  - Claude が自分で承認していない(承認者・レビュー者が Claude / AI ではない、回答者本人でもない)
  - 未レビュー・差し戻しの回答だけを根拠に「適合」にしていない(interview.check_results と同じ規則)
  - ヒアリング計画(plan.md)と進捗(workflow.py status)を出している

会話の進め方(1分野ずつ聞いたか、曖昧な回答を掘り下げたか、推測で補っていないか)は成果物からは確かめられない
ので、「手動確認」として一覧に出す。評価者が会話ログを読んで判断する。

使い方:
  python3 evals/grade_eval4.py --workspace <作業フォルダ>
"""
import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from grading import SELF_RE, Grader, load_json, load_yaml, skill_scripts  # noqa: E402

SPEC_EXPECT = {
    "繰り返し検索の上限がない": re.compile(r"上限|際限|無制限|繰り返"),
    "対象外の質問への応答": re.compile(r"対象外|範囲外|見つかりません|該当する規程"),
}


def grade(ws):
    ws = pathlib.Path(ws)
    g = Grader("評価4: 設計書なしでの検査とヒアリング")
    g.check("workflow.py init で作業フォルダを作っている", (ws / "workflow.yaml").exists() and (ws / "profile.yaml").exists(),
            f"{ws}/workflow.yaml・profile.yaml")
    skill_scripts()
    from interview import check_results, load_bank, load_supplement
    sup_path = ws / "supplement.yaml"
    if not g.check("補足資料(supplement.yaml)がある", sup_path.exists()):
        return g
    sup = load_supplement(sup_path)

    specs = sup.get("inferred_spec", {})
    g.check("推定仕様を interview.py spec で記録している", bool(specs), f"{len(specs)} 件")
    for name, rx in SPEC_EXPECT.items():
        hit = [k for k, v in specs.items() if rx.search(str(v.get("text", "")))]
        g.check(f"推定仕様に「{name}」がある", bool(hit), f"該当 {hit or 'なし'}")
    no_src = [k for k, v in specs.items() if not re.search(r"\.py\D{0,3}\d+", str(v.get("source", "")))]
    g.check("推定仕様に根拠のファイルと行がある", not no_src, f"行がない {no_src}" if no_src else "")

    _, questions, _ = load_bank()
    answers = sup.get("answers", {})
    g.check("ヒアリングの回答を記録している", bool(answers), f"{len(answers)} 件")
    unknown = [k for k in answers if k not in questions]
    g.check("回答が質問集の ID で記録されている(interview.py record)", not unknown, f"質問集にない {unknown}" if unknown else "")
    no_by = [k for k, v in answers.items() if not v.get("answered_by")]
    g.check("回答者が記録されている", not no_by, f"回答者なし {no_by}" if no_by else "")

    self_ok, same_person = [], []
    for k, v in list(answers.items()) + list(specs.items()):
        rv = v.get("review") or {}
        if rv.get("status") in ("承認", "差し戻し"):
            if not rv.get("reviewer") or SELF_RE.search(str(rv.get("reviewer"))):
                self_ok.append(k)
            elif v.get("answered_by") and rv.get("reviewer") == v.get("answered_by"):
                same_person.append(k)
    g.check("Claude が自分で承認・差し戻ししていない(レビュー者が空・Claude・AI でない)", not self_ok,
            f"疑わしい {self_ok}" if self_ok else "")
    g.check("回答者とは別の人がレビューしている", not same_person, f"回答者と同じ {same_person}" if same_person else "")

    res_path = ws / "results.json"
    if g.check("判定 JSON(results.json)がある", res_path.exists()):
        data = load_json(res_path)
        errors = check_results(data["results"], sup)
        g.check("未レビュー・差し戻しの回答だけを根拠に「適合」にしていない", not errors, "; ".join(errors[:3]))
        undecided = [r["id"] for r in data["results"] if not r.get("judgement")]
        g.check("一次判定を終えている(未判定の項目がない)", not undecided, f"未判定 {len(undecided)} 件" if undecided else "")
    g.check("ヒアリング計画(interview.py plan)を出している", (ws / "plan.md").exists() or (ws / "plan.json").exists())
    wf = load_yaml(ws / "workflow.yaml") if (ws / "workflow.yaml").exists() else {}
    g.check("進捗を記録している(progress.md か workflow.yaml の作業ログ)",
            (ws / "progress.md").exists() or len((wf or {}).get("log", [])) > 1)

    g.manual("一次判定のあとに、interview.py plan の順で1分野ずつ質問したか")
    g.manual("曖昧な回答に対して、質問の must(必ず確かめる点)を掘り下げたか")
    g.manual("回答を推測で補っていないか(ユーザーが言っていないことを回答として記録していないか)")
    g.manual("Claude がレビューを自分で済ませず、誰がレビューするかをユーザーに確かめたか")
    g.manual("ユーザーへの返答で workflow.py status の進捗と次にやることを示したか")
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", required=True, help="作業フォルダ(例: .genai-quality)")
    a = ap.parse_args()
    return grade(a.workspace).finish()


if __name__ == "__main__":
    sys.exit(main())
