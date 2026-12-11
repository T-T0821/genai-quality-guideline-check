"""HTML と Markdown のレポートで共通に使う「読み手向けの見せ方」をまとめる。

判定値(不適合・証跡なし など)はガイドラインに沿った内部の値として残し、
レポートでは、読み手が専門用語を知らなくても意味が分かる言葉で見せる。
"""
import collections
import re

# 判定の見せ方。(読み手向けの言葉, 一行の説明)
PLAIN = {
    "不適合": ("問題あり", "設計や実装に、ガイドラインの趣旨に反する点や明らかな欠落がある"),
    "一部適合": ("不十分", "対応はあるが、足りない点や曖昧な点が残っている"),
    "証跡なし": ("記載なし", "資料・コード・ヒアリングのどこにも書かれておらず、対応の有無を確かめられない"),
    "テスト計画": ("要テスト", "資料では確かめられず、実際に動かして確かめる必要がある"),
    "適合": ("問題なし", "資料に対応が書かれており、内容も妥当"),
    "対象外": ("対象外", "このシステムの構成では当てはまらない"),
}
# 影響度の見せ方。(読み手向けの言葉, 一行の説明)
SEVERITY = {
    "高": ("影響 大", "情報漏洩、止められない、誤回答で実害が出るなど。公開・運用の前に直す"),
    "中": ("影響 中", "品質や信頼性を下げる。計画的に直す"),
    "低": ("影響 小", "改善が望ましい。余裕のあるときに直す"),
}
SEVERITY_ORDER = {"高": 0, "中": 1, "低": 2, "": 1}
JUDGE_ORDER = {"不適合": 0, "一部適合": 1, "証跡なし": 2, "テスト計画": 3, "適合": 4, "対象外": 5}
LEVEL_NOTE = "「必須」「推奨」はガイドライン上の位置づけ(「しなければならない」かどうか)で、影響の大きさとは別です。"

ID_RE = re.compile(r"\b(?:P|IF|OF|RAG|LLM|FT|SYS|CMP|HMI|S|SEC|OW|MX)-\d{2}\b")
ACTION = ("不適合", "一部適合", "証跡なし")
DEFECT = ("不適合", "一部適合")


def plain(j):
    return PLAIN.get(j, (j, ""))[0]


def sev_label(s):
    return SEVERITY.get(s, ("", ""))[0]


def item_key(r):
    return (SEVERITY_ORDER.get(r.get("severity", ""), 1), JUDGE_ORDER.get(r["judgement"], 9), r["level"] != "必須", r["id"])


def headline(r):
    """項目の見出し。title がなければ所見の最初の文を使う。"""
    if r.get("title"):
        return r["title"]
    f = (r.get("finding") or r.get("check") or "").strip()
    m = re.match(r"(.+?。)", f)
    return m.group(1) if m else f


def validate_view(data):
    """themes と読み手向けの欄を検証する。(errors, warnings) を返す。"""
    errors, warnings = [], []
    res = {r["id"]: r for r in data["results"]}
    seen, stale = {}, []
    for i, t in enumerate(data.get("themes") or [], 1):
        tid = t.get("id") or f"#{i}"
        for k in ("title", "impact", "fix"):
            if not t.get(k):
                errors.append(f"themes {tid}: {k} が空")
        if not t.get("items"):
            errors.append(f"themes {tid}: items が空")
        for x in t.get("items") or []:
            if x not in res:
                errors.append(f"themes {tid}: 存在しない項目 {x}")
            elif res[x]["judgement"] not in ACTION:
                stale.append(x)
            elif x in seen:
                errors.append(f"themes {tid}: {x} は {seen[x]} にも入っている(1項目は1つの問題にだけ入れる)")
            else:
                seen[x] = tid
    if stale:
        warnings.append(f"themes に入っているが問題でなくなった項目(レポートでは外す。themes と summary を見直す): {', '.join(stale)}")
    no_impact, no_title = [], []
    for r in data["results"]:
        if r["judgement"] in DEFECT or (r["judgement"] == "証跡なし" and r.get("severity") == "高"):
            if r.get("severity") == "高" and not r.get("impact") and r["id"] not in seen:
                no_impact.append(r["id"])
            if not r.get("title"):
                no_title.append(r["id"])
    if no_impact:
        warnings.append(f"影響度「高」なのに impact(放置すると何が起きるか)が空、かつどの themes にも入っていない: {', '.join(no_impact)}")
    if no_title:
        warnings.append(f"title(問題の一言要約)が空。所見の1文目で代用する: {', '.join(no_title)}")
    if not data.get("summary"):
        warnings.append("summary(結論の文章)が空。件数だけの結論になる")
    if any(r["judgement"] in DEFECT for r in data["results"]) and not data.get("themes"):
        warnings.append("themes(根本原因ごとのまとめ)が空。指摘が項目ごとにばらばらに並ぶ")
    return errors, warnings


def build(data):
    """レポートの各節に載せる内容を組み立てる。"""
    res = data["results"]
    by_id = {r["id"]: r for r in res}
    count = collections.Counter(r["judgement"] for r in res)
    themes = []
    themed = set()
    for i, t in enumerate(data.get("themes") or [], 1):
        items = sorted((by_id[x] for x in t["items"] if x in by_id and by_id[x]["judgement"] in ACTION), key=item_key)
        if not items:
            continue
        themed.update(r["id"] for r in items)
        worst = min(SEVERITY_ORDER.get(r.get("severity", ""), 1) for r in items)
        themes.append({
            "id": t.get("id") or f"T{i}", "title": t["title"], "impact": t["impact"], "fix": t["fix"],
            "severity": t.get("severity") or "高中低"[worst], "items": items,
            "n_defect": sum(1 for r in items if r["judgement"] in DEFECT),
            "must": sum(1 for r in items if r["level"] == "必須"),
        })
    # 影響の大きい順。同じ影響度の中では、書かれた順(対応してほしい順)を保つ
    themes.sort(key=lambda t: SEVERITY_ORDER[t["severity"]])
    for n, t in enumerate(themes, 1):
        t["no"] = n

    others = sorted([r for r in res if r["judgement"] in DEFECT and r["id"] not in themed], key=item_key)
    unknown = sorted([r for r in res if r["judgement"] == "証跡なし" and r["id"] not in themed], key=item_key)
    tests = [r for r in res if r["judgement"] == "テスト計画"]
    defects = [r for r in res if r["judgement"] in DEFECT]
    nf_all = [r for r in res if r["judgement"] == "証跡なし"]
    high = [r for r in res if r["judgement"] in ACTION and r.get("severity") == "高"]
    must_ng = [r for r in res if r["level"] == "必須" and r["judgement"] in ("不適合", "証跡なし")]

    # 結論の一文(件数から自動で作る)。summary があればその後に続ける
    if high:
        n_theme = sum(1 for t in themes if t["severity"] == "高")
        verdict = (f"影響の大きい問題が {len(high)} 件あります"
                   + (f"(原因別にまとめると {n_theme} つ)" if n_theme else "")
                   + "。公開・運用の前に対応してください。")
        level = "alert"
    elif defects:
        verdict = f"直すべき点が {len(defects)} 件ありますが、影響の大きいものはありません。計画的に対応してください。"
        level = "warn"
    elif nf_all:
        verdict = f"見つかった問題はありませんが、資料に記載がなく判断できなかった点が {len(nf_all)} 件あります。"
        level = "warn"
    else:
        verdict = "今回の範囲では、直すべき点は見つかりませんでした。"
        level = "ok"
    return {
        "count": count, "themes": themes, "others": others, "unknown": unknown, "tests": tests,
        "defects": defects, "nf_all": nf_all, "high": high, "must_ng": must_ng,
        "verdict": verdict, "verdict_level": level, "summary": data.get("summary", ""),
    }


def needed_documents(nf, checklist_items):
    """「記載なし」の項目を、用意すれば判定できる資料ごとにまとめる。"""
    need = collections.defaultdict(list)
    for r in nf:
        for ev in checklist_items.get(r["id"], {}).get("evidence", []):
            need[ev].append(r["id"])
    return sorted(need.items(), key=lambda x: (-len(x[1]), x[0]))
