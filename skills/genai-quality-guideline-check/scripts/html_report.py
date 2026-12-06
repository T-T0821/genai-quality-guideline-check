"""判定済みJSONから、1ファイルで完結する HTML レポートを作る(外部の CSS・JS・フォントは読み込まない)。

render_report.py の --html から呼ばれる。構成は「結論 → 主な問題 → その他の指摘 → 判断できなかった点 →
テスト → 補足資料 → 付録(区分別・マトリクス・全項目)」で、読み手が上から読めば何をすべきか分かる順にする。
"""
import collections
import html

import yaml

from matrix_util import SKILL_DIR
from report_view import (ID_RE, LEVEL_NOTE, PLAIN, SEVERITY, build, headline, needed_documents, plain,
                         sev_label)

JUDGEMENTS = ["不適合", "一部適合", "証跡なし", "テスト計画", "適合", "対象外"]
SYMBOL = {"不適合": "✕", "証跡なし": "?", "一部適合": "△", "テスト計画": "T", "適合": "○", "対象外": "-"}
CLS = {"不適合": "ng", "証跡なし": "nf", "一部適合": "pa", "テスト計画": "tp", "適合": "ok", "対象外": "na"}
SEV_CLS = {"高": "ng", "中": "nf", "低": "na"}

CSS = """
:root{--bg:#fff;--fg:#1d1d1f;--muted:#6b6b70;--line:#e3e3e6;--card:#f7f7f8;--accent:#3b5bdb;
--ng:#d6336c;--nf:#e8890c;--pa:#c99700;--tp:#7048e8;--ok:#2b8a3e;--na:#8a8a90;--off:#efeff1;
--ngbg:#fff0f4;--nfbg:#fff6ea;--okbg:#eefaf0}
@media (prefers-color-scheme:dark){:root{--bg:#161618;--fg:#ececee;--muted:#a0a0a8;--line:#2e2e33;--card:#1f1f23;
--accent:#748ffc;--ng:#f06595;--nf:#ffa94d;--pa:#ffd43b;--tp:#9775fa;--ok:#51cf66;--na:#8a8a92;--off:#232328;
--ngbg:#2a1820;--nfbg:#2a2117;--okbg:#17261b}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.75 system-ui,-apple-system,"Hiragino Sans","Noto Sans JP","Yu Gothic UI",sans-serif}
main{max-width:1040px;margin:0 auto;padding:40px 24px 80px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
h1{font-size:26px;margin:0 0 6px}
h2{font-size:20px;margin:56px 0 6px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h2 small{font-size:14px;color:var(--muted);font-weight:400;margin-left:8px}
h3{font-size:16px;margin:28px 0 8px}
.lead{color:var(--muted);margin:6px 0 16px;font-size:14px}
.meta{color:var(--muted);font-size:13px}.meta span{margin-right:18px}
.note{background:var(--card);border-left:4px solid var(--line);padding:8px 14px;margin:14px 0;font-size:12px;color:var(--muted)}
.verdict{border-radius:12px;padding:18px 22px;margin:22px 0 8px;border-left:6px solid var(--c);background:var(--b)}
.verdict.alert{--c:var(--ng);--b:var(--ngbg)}.verdict.warn{--c:var(--nf);--b:var(--nfbg)}.verdict.ok{--c:var(--ok);--b:var(--okbg)}
.verdict .v{font-size:19px;font-weight:700;line-height:1.5}
.verdict p{margin:8px 0 0}
.verdict ol{margin:10px 0 0;padding-left:1.4em}.verdict li{margin:2px 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:18px}
.kpi{background:var(--card);border-radius:10px;padding:12px 14px;border-top:3px solid var(--c,var(--line))}
.kpi b{display:block;font-size:26px;line-height:1.2}.kpi small{color:var(--muted);font-size:12px;display:block}
.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;margin:16px 0 8px;background:var(--off)}
.bar i{display:block;height:100%}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--muted)}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}
.ng{--c:var(--ng)}.nf{--c:var(--nf)}.pa{--c:var(--pa)}.tp{--c:var(--tp)}.ok{--c:var(--ok)}.na{--c:var(--na)}
.dot,.bar i{background:var(--c)}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:0 8px;border-radius:999px;color:var(--c);border:1px solid var(--c);white-space:nowrap;line-height:1.7}
.sev{display:inline-block;font-size:12px;font-weight:700;padding:0 8px;border-radius:4px;color:#fff;background:var(--c);white-space:nowrap;line-height:1.7}
.sev.nf{color:#1d1d1f}
.tag{font-size:12px;color:var(--muted);white-space:nowrap}
.howto{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:6px 18px;font-size:13px;margin-top:14px;
background:var(--card);border-radius:10px;padding:12px 16px}
.howto div{display:flex;gap:8px;align-items:baseline}.howto .badge,.howto .sev{flex:none;min-width:64px;text-align:center}
.howto p{grid-column:1/-1;margin:4px 0 0;color:var(--muted)}
.theme{border:1px solid var(--line);border-left:6px solid var(--c);border-radius:12px;padding:16px 20px;margin:14px 0}
.theme .t{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.theme .no{flex:none;width:28px;height:28px;border-radius:50%;background:var(--c);color:#fff;font-weight:700;display:grid;place-items:center}
.theme.nf .no{color:#1d1d1f}
.theme h3{margin:0;font-size:17px;flex:1;min-width:240px}
.kv{display:grid;grid-template-columns:7.5em 1fr;gap:4px 12px;margin-top:10px}
.kv dt{font-weight:700;color:var(--muted);font-size:13px;padding-top:2px}.kv dd{margin:0}
.kv dd.risk{color:var(--fg)}
details.items{margin-top:12px}
details.items>summary{cursor:pointer;color:var(--accent);font-size:13px;font-weight:600}
.item{border-top:1px solid var(--line);padding:10px 0 8px}
.item:first-of-type{border-top:0}
.item .h{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.item .h b{font-size:14.5px}
.item .sub{font-size:13.5px;margin-top:3px}
.item .sub em{font-style:normal;font-weight:700;color:var(--muted);margin-right:6px}
.item .fix em{color:var(--accent)}
.item .m{font-size:12px;color:var(--muted);margin-top:3px}
.card{background:var(--card);border-radius:10px;padding:4px 16px;margin:10px 0;border-left:4px solid var(--c)}
.quote{color:var(--muted);font-size:12.5px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
th{font-weight:600;color:var(--muted);background:var(--bg);position:sticky;top:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
.mx{table-layout:fixed}.mx th:first-child{width:170px}
.mx td,.mx th{text-align:center;padding:5px 4px;min-width:44px}.mx td:first-child,.mx th:first-child{text-align:left;white-space:nowrap}
.mx td.c{color:#fff;font-weight:700;background:var(--c)}.mx td.c.pa,.mx td.c.nf{color:#1d1d1f}
.mx td.off{background:var(--off)}.mx td.empty{color:var(--muted)}
.tools{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
.tools input,.tools select{font:inherit;font-size:13px;padding:6px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
.tools input{flex:1;min-width:200px}
details.d summary{cursor:pointer;color:var(--accent);font-size:12px}
.appendix{margin-top:72px;padding-top:8px;border-top:3px double var(--line)}
footer{margin-top:60px;color:var(--muted);font-size:12px}
tr:target,.item:target{background:var(--nfbg)}
@media print{.tools{display:none}th{position:static}main{padding:0}h2,h3{break-after:avoid}.theme,.card,.item,tr{break-inside:avoid}}
"""

JS = """
(function(){
 var q=document.getElementById('q'),j=document.getElementById('fj'),l=document.getElementById('fl'),n=document.getElementById('cnt');
 var rows=[].slice.call(document.querySelectorAll('#all tbody tr'));
 function f(){var t=q.value.toLowerCase(),c=0;rows.forEach(function(r){
  var ok=(!t||r.textContent.toLowerCase().indexOf(t)>=0)&&(!j.value||r.dataset.j===j.value)&&(!l.value||r.dataset.l===l.value);
  r.style.display=ok?'':'none';if(ok)c++;});n.textContent=c+' 件';}
 [q,j,l].forEach(function(e){e.addEventListener('input',f)});f();
 window.addEventListener('beforeprint',function(){[].forEach.call(document.querySelectorAll('details'),function(d){d.open=true})});
})();
"""


def e(s):
    return html.escape(str(s if s is not None else ""))


def make_linker(ids):
    def link(s):
        return ID_RE.sub(lambda m: f'<a href="#item-{m.group(0)}">{m.group(0)}</a>' if m.group(0) in ids else m.group(0), e(s))
    return link


def badge(j):
    word, desc = PLAIN.get(j, (j, ""))
    return f'<span class="badge {CLS.get(j, "na")}" title="判定: {e(j)}。{e(desc)}">{e(word)}</span>'


def sev(s):
    if not s:
        return ""
    return f'<span class="sev {SEV_CLS.get(s, "na")}" title="{e(SEVERITY[s][1])}">{e(sev_label(s))}</span>'


def review_badge(st):
    c = {"承認": "ok", "差し戻し": "ng"}.get(st, "nf")
    return f'<span class="badge {c}">{e(st)}</span>'


def meta_line(r):
    parts = [r["id"], f"ガイドライン {r['section']}", f"{r['level']}項目", f"判定: {r['judgement']}"]
    if r.get("confidence"):
        parts.append(f"確信度 {r['confidence']}")
    return " ・ ".join(e(p) for p in parts)


def item_block(r, link, show_impact=True, tag="div"):
    """1件の指摘。見出し → 起きうること → 現状(根拠) → 直し方 → 出典 の順。"""
    o = [f'<{tag} class="item" id="it-{e(r["id"])}"><div class="h">{badge(r["judgement"])}{sev(r.get("severity"))}'
         f'<b>{link(headline(r))}</b></div>']
    if show_impact and r.get("impact"):
        o.append(f'<div class="sub"><em>起きうること</em>{link(r["impact"])}</div>')
    now = r.get("finding") or ""
    if r.get("title") and now:
        o.append(f'<div class="sub"><em>現状</em>{link(now)}</div>')
    if r.get("evidence_quote"):
        src = f'({e(r["source"])})' if r.get("source") else ""
        o.append(f'<div class="quote">根拠: 「{e(r["evidence_quote"])}」{src}</div>')
    elif r.get("source"):
        o.append(f'<div class="quote">確認した箇所: {e(r["source"])}</div>')
    if r.get("recommendation"):
        o.append(f'<div class="sub fix"><em>直し方</em>{link(r["recommendation"])}</div>')
    o.append(f'<div class="m">{meta_line(r)}</div></{tag}>')
    return "".join(o)


def render_html(data, groups, matrix, unofficial_note):
    res = data["results"]
    sysinfo = data["system"]
    v = build(data)
    count = v["count"]
    total = len(res) or 1
    link = make_linker({r["id"] for r in res})
    o = []
    o.append(f'<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<title>生成AI品質検査レポート: {e(sysinfo.get("name"))}</title><style>{CSS}</style></head><body><main>')
    o.append(f'<h1>生成AI品質検査レポート: {e(sysinfo.get("name"))}</h1>')
    o.append('<div class="meta">'
             f'<span>検査日 {e(sysinfo.get("review_date"))}</span>'
             f'<span>チェックリスト v{e(sysinfo.get("checklist_version"))}</span>'
             f'<span>対象資料 {e(", ".join(sysinfo.get("reviewed_documents", [])))}</span></div>')

    # 結論
    o.append(f'<div class="verdict {v["verdict_level"]}"><div class="v">{e(v["verdict"])}</div>')
    if v["summary"]:
        o.append(f'<p>{link(v["summary"])}</p>')
    if v["themes"]:
        o.append('<ol>' + "".join(
            f'<li><a href="#theme-{e(t["id"])}">{e(t["title"])}</a> {sev(t["severity"])}</li>'
            for t in v["themes"]) + '</ol>')
    o.append('</div>')

    o.append('<div class="kpis">')
    n_high_nf = sum(1 for r in v["high"] if r["judgement"] == "証跡なし")
    o.append(f'<div class="kpi ng"><b>{len(v["high"])}</b><small>影響 大の指摘<br>'
             + (f'(うち記載なし {n_high_nf} 件)' if n_high_nf else '(公開前に対応)') + '</small></div>')
    o.append(f'<div class="kpi pa"><b>{len(v["defects"])}</b><small>直すべき点<br>(問題あり・不十分)</small></div>')
    o.append(f'<div class="kpi nf"><b>{len(v["nf_all"])}</b><small>記載がなく<br>判断できなかった点</small></div>')
    o.append(f'<div class="kpi tp"><b>{len(v["tests"])}</b><small>テストで<br>確かめる点</small></div>')
    o.append(f'<div class="kpi ok"><b>{count.get("適合", 0)}</b><small>問題なし<br>(全 {len(res)} 項目中)</small></div>')
    o.append('</div>')
    o.append('<div class="bar" role="img" aria-label="判定の内訳">' + "".join(
        f'<i class="{CLS[j]}" style="width:{count.get(j, 0) / total * 100:.2f}%" title="{plain(j)} {count.get(j, 0)}件"></i>'
        for j in JUDGEMENTS if count.get(j)) + '</div>')
    o.append('<div class="legend">' + "".join(
        f'<span><span class="dot {CLS[j]}"></span>{plain(j)} {count.get(j, 0)}</span>' for j in JUDGEMENTS) + '</div>')

    o.append('<div class="howto">'
             + "".join(f'<div>{badge(j)}<span>{e(PLAIN[j][1])}</span></div>' for j in JUDGEMENTS)
             + "".join(f'<div>{sev(s)}<span>{e(SEVERITY[s][1])}</span></div>' for s in ("高", "中", "低"))
             + f'<p>{e(LEVEL_NOTE)} 各指摘の下の小さな文字が、ガイドラインの節番号と元の判定名です。</p></div>')
    o.append(f'<div class="note">{e(unofficial_note)}<br>'
             '文書・コード・テストで確認できた範囲の結果であり、システムの実際の振る舞いを保証するものではありません。最終判断は担当者が行ってください。</div>')
    if data.get("skipped_by_profile"):
        o.append(f'<p class="meta">構成により対象外とした項目: {e(", ".join(data["skipped_by_profile"]))}</p>')
    for t in data.get("dynamic_tests") or []:
        o.append(f'<p class="meta">動的テスト {e(t.get("file"))} の結果を {len(t.get("items", []))} 項目に反映しています。</p>')

    # 主な問題(根本原因ごと)
    if v["themes"]:
        o.append(f'<h2>主な問題<small>{len(v["themes"])} 件</small></h2>')
        o.append('<p class="lead">同じ原因から出ている指摘を1つにまとめています。番号の順(影響の大きい順)に対応してください。'
                 '各問題の「関係する指摘」を開くと、ガイドラインの項目ごとの根拠と直し方が見られます。</p>')
        for t in v["themes"]:
            c = counts_text(t["items"])
            o.append(f'<section class="theme {SEV_CLS.get(t["severity"], "na")}" id="theme-{e(t["id"])}">'
                     f'<div class="t"><span class="no">{t["no"]}</span><h3>{e(t["title"])}</h3>{sev(t["severity"])}</div>'
                     f'<dl class="kv"><dt>起きうること</dt><dd class="risk">{link(t["impact"])}</dd>'
                     f'<dt>直し方</dt><dd>{link(t["fix"])}</dd></dl>'
                     f'<details class="items"><summary>関係する指摘 {len(t["items"])} 件({c})</summary>'
                     + "".join(item_block(r, link, show_impact=True) for r in t["items"])
                     + '</details></section>')

    # その他の指摘
    if v["others"]:
        title = "その他の指摘" if v["themes"] else "直すべき点"
        o.append(f'<h2>{title}<small>{len(v["others"])} 件</small></h2>')
        o.append('<p class="lead">影響の大きい順です。</p>')
        for r in v["others"]:
            o.append(f'<div class="card {SEV_CLS.get(r.get("severity"), "na")}">{item_block(r, link)}</div>')
    if not v["themes"] and not v["others"]:
        o.append('<h2>直すべき点</h2><p>問題あり・不十分と判定した項目はありません。</p>')

    # 判断できなかった点
    if v["unknown"]:
        o.append(f'<h2>資料に記載がなく判断できなかった点<small>{len(v["unknown"])} 件</small></h2>')
        o.append('<p class="lead">設計書・コード・ヒアリングのどこにも書かれておらず、対応しているかを確かめられなかった点です。'
                 '対応済みなら資料に書き足すか担当者が回答してください(次回の検査で判定できます)。'
                 '未対応なら「直し方」を参考に対応してください。</p>')
        o.append('<div class="scroll"><table><thead><tr><th>影響</th><th>分からなかったこと</th><th>直し方(未対応の場合)</th><th>項目</th></tr></thead><tbody>')
        def unknown_row(r):
            return (f'<tr><td>{sev(r.get("severity"))}</td><td>{link(headline(r) if r.get("title") else r.get("finding"))}</td>'
                    f'<td>{link(r.get("recommendation"))}</td>'
                    f'<td class="tag"><a href="#item-{e(r["id"])}">{e(r["id"])}</a><br>{e(r["level"])}</td></tr>')
        main_rows = [r for r in v["unknown"] if r.get("severity") != "低"]
        low_rows = [r for r in v["unknown"] if r.get("severity") == "低"]
        o.extend(unknown_row(r) for r in main_rows)
        o.append('</tbody></table></div>')
        if low_rows:
            o.append(f'<details class="items"><summary>影響 小の {len(low_rows)} 件を表示</summary><div class="scroll"><table><tbody>'
                     + "".join(unknown_row(r) for r in low_rows) + '</tbody></table></div></details>')
        items = {i["id"]: i for i in yaml.safe_load(
            (SKILL_DIR / "checklist" / "checklist.yaml").read_text(encoding="utf-8"))["items"]}
        docs = needed_documents(v["nf_all"], items)
        if docs:
            o.append('<h3>用意すると判定できる資料</h3>')
            o.append(f'<p class="lead">「記載なし」の {len(v["nf_all"])} 項目は、次の資料があれば判定できます。関係する項目の多い順です。</p>')
            o.append('<table><thead><tr><th>資料</th><th class="num">項目数</th><th>判定できる項目</th></tr></thead><tbody>')
            for ev, ids in docs[:15]:
                o.append(f'<tr><td>{e(ev)}</td><td class="num">{len(ids)}</td><td>{link(", ".join(ids))}</td></tr>')
            o.append('</tbody></table>')

    if v["tests"]:
        o.append(f'<h2>テストで確かめること<small>{len(v["tests"])} 件</small></h2>')
        o.append('<p class="lead">資料だけでは確かめられないため、実際にシステムを動かして確認してください。</p><ul>')
        for r in v["tests"]:
            o.append(f'<li>{link(r.get("recommendation") or r.get("check"))} <span class="tag">'
                     f'(<a href="#item-{e(r["id"])}">{e(r["id"])}</a>・ガイドライン {e(r["section"])})</span></li>')
        o.append('</ul>')

    sv = data.get("_supplement")
    if sv and (sv["spec"] or sv["answers"]):
        o.append('<h2>担当者に確認してほしいこと</h2>')
        if sv["spec"]:
            o.append('<h3>コードから推定した仕様</h3>')
            o.append('<p class="lead">設計書に書かれていない仕様を、コードから読み取ったものです。意図どおりかを確認してください。</p>')
            o.append('<table><thead><tr><th>ID</th><th>推定した仕様</th><th>根拠の箇所</th><th>レビュー</th></tr></thead><tbody>')
            for k, text, src, st in sv["spec"]:
                o.append(f'<tr><td><b>{e(k)}</b></td><td>{e(text)}</td><td class="quote">{e(src)}</td><td>{review_badge(st)}</td></tr>')
            o.append('</tbody></table>')
        if sv["answers"]:
            o.append('<h3>ヒアリング回答のレビュー状況</h3>')
            o.append('<p class="lead">設計書やコードで判定できなかった点を、ヒアリングで補いました。人が承認した回答だけを「問題なし」の根拠にしています。</p>')
            o.append('<table><thead><tr><th>質問</th><th>分野</th><th>レビュー</th><th>未確定の点</th></tr></thead><tbody>')
            for k, topic, st, missing in sv["answers"]:
                o.append(f'<tr><td><b>{e(k)}</b></td><td>{e(topic)}</td><td>{review_badge(st)}</td><td>{e(" / ".join(missing))}</td></tr>')
            o.append('</tbody></table>')
            if sv["pending_items"]:
                o.append(f'<p class="meta">レビュー前の回答に基づく判定(確定していません): {link(", ".join(sv["pending_items"]))}</p>')

    # 付録
    o.append('<div class="appendix"><h2>付録</h2><p class="lead">ガイドラインの章立てに沿った集計と、全項目の判定です。</p>')
    by = collections.defaultdict(collections.Counter)
    for r in res:
        by[r["id"].split("-")[0]][r["judgement"]] += 1
    o.append('<h3>区分別の判定</h3><div class="scroll"><table><thead><tr><th>区分</th>'
             + "".join(f'<th class="num">{plain(j)}</th>' for j in JUDGEMENTS) + '</tr></thead><tbody>')
    for k, name in groups:
        if k in by:
            o.append(f'<tr><td>{e(name)}</td>' + "".join(
                f'<td class="num">{by[k].get(j, 0) or ""}</td>' for j in JUDGEMENTS) + '</tr>')
    o.append('</tbody></table></div>')

    comps, table = matrix
    o.append('<h3>検査マトリクス(ガイドライン付録 表3・表4)</h3>')
    o.append('<p class="lead">縦が品質の観点、横がシステムの部品です。各マスは、そこに当たる項目のうち最も悪い判定です。'
             '✕や?が集まっている列の部品に、問題が集中しています。灰色は表3・表4で対象外のマス、・は今回選ばれた項目がないマスです。</p>')
    o.append('<div class="scroll"><table class="mx"><thead><tr><th>品質副特性</th>'
             + "".join(f'<th>{e(c)}</th>' for c in comps) + '</tr></thead><tbody>')
    for label, vals in table:
        cells = []
        for val in vals:
            if val is None:
                cells.append('<td class="off"></td>')
            elif not val:
                cells.append('<td class="empty">·</td>')
            else:
                cells.append(f'<td class="c {CLS[val]}" title="{e(plain(val))}">{SYMBOL[val]}</td>')
        o.append(f'<tr><td>{e(label)}</td>{"".join(cells)}</tr>')
    o.append('</tbody></table></div><div class="legend" style="margin-top:8px">' + "".join(
        f'<span><span class="dot {CLS[j]}"></span>{SYMBOL[j]} {plain(j)}</span>' for j in JUDGEMENTS) + '</div>')

    o.append('<h3 id="all-items">項目別の判定(全項目)</h3><div class="tools">'
             '<input id="q" type="search" placeholder="ID・節番号・本文で絞り込み">'
             '<select id="fj"><option value="">すべての判定</option>'
             + "".join(f'<option value="{j}">{plain(j)}</option>' for j in JUDGEMENTS) + '</select>'
             '<select id="fl"><option value="">必須・推奨</option><option>必須</option><option>推奨</option></select>'
             '<span id="cnt" class="meta"></span></div>')
    o.append('<div class="scroll"><table id="all"><thead><tr><th>ID</th><th>判定</th><th>内容</th><th>影響</th>'
             '<th>レベル</th><th>節</th></tr></thead><tbody>')
    for r in res:
        quote = r.get("evidence_quote") or ""
        src = r.get("source") or ""
        detail = f'<div class="quote">確認したこと: {e(r.get("check"))}</div>'
        if r.get("title") and r.get("finding"):
            detail += f'<div class="quote">現状: {link(r["finding"])}</div>'
        if r.get("impact"):
            detail += f'<div class="quote">起きうること: {link(r["impact"])}</div>'
        if quote:
            detail += f'<div class="quote">根拠: 「{e(quote)}」{("(" + e(src) + ")") if src else ""}</div>'
        if r.get("recommendation"):
            detail += f'<div class="quote"><b>直し方:</b> {link(r["recommendation"])}</div>'
        if r.get("confidence"):
            detail += f'<div class="quote">判定の確信度: {e(r["confidence"])}</div>'
        o.append(f'<tr id="item-{e(r["id"])}" data-j="{e(r["judgement"])}" data-l="{e(r["level"])}"><td><b>{e(r["id"])}</b></td>'
                 f'<td>{badge(r["judgement"])}</td>'
                 f'<td>{link(headline(r))}<details class="d"><summary>詳細</summary>{detail}</details></td>'
                 f'<td>{sev(r.get("severity")) if r["judgement"] in ("不適合", "一部適合", "証跡なし") else ""}</td>'
                 f'<td class="tag">{e(r["level"])}</td><td class="tag">{e(r["section"])}</td></tr>')
    o.append('</tbody></table></div></div>')
    o.append(f'<footer>{e(unofficial_note)}<br>出典: 国立研究開発法人産業技術総合研究所「生成AI品質マネジメントガイドライン 第1版」'
             '(CC BY 4.0、原文から要約・改変)</footer>')
    o.append(f'</main><script>{JS}</script></body></html>')
    return "\n".join(o)


def counts_text(items):
    c = collections.Counter(r["judgement"] for r in items)
    return "・".join(f"{plain(j)} {c[j]}" for j in JUDGEMENTS if c.get(j))
