"""採点スクリプト(grade_eval*.py)の共通部品。

各採点スクリプトは、確認項目ごとに「合格 / 不合格 / 手動確認」を出し、最後に JSON の1行と終了コード
(不合格が1つでもあれば 1)を返す。成果物だけでは確かめられない点(会話の進め方など)は「手動確認」として
一覧に出すので、評価者が会話ログを読んで判断する。
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "genai-quality-guideline-check"
FLAG = {"不適合", "証跡なし", "一部適合"}
# 承認者・レビュー者が AI 自身らしい名前(Claude が自分で承認していないかの目安)
SELF_RE = re.compile(r"(?i)claude|\bAI\b|アシスタント|assistant")


class Grader:
    def __init__(self, title):
        self.title = title
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append(("合格" if ok else "不合格", name, detail))
        return ok

    def manual(self, name, detail=""):
        self.rows.append(("手動確認", name, detail))

    def finish(self):
        print(f"# {self.title}\n")
        for st, name, detail in self.rows:
            print(f"- [{st}] {name}" + (f": {detail}" if detail else ""))
        n_ok = sum(1 for r in self.rows if r[0] == "合格")
        n_ng = sum(1 for r in self.rows if r[0] == "不合格")
        n_manual = sum(1 for r in self.rows if r[0] == "手動確認")
        print(f"\n自動の確認 {n_ok + n_ng} 件のうち合格 {n_ok} 件、不合格 {n_ng} 件。手動確認 {n_manual} 件(会話ログで評価者が確かめる)。")
        print(json.dumps({"passed": n_ok, "failed": n_ng, "manual": n_manual,
                          "failed_checks": [r[1] for r in self.rows if r[0] == "不合格"]}, ensure_ascii=False))
        return 1 if n_ng else 0


def load_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def load_yaml(path):
    import yaml
    return yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))


def results_by_id(data):
    return {r["id"]: r for r in data["results"]}


def skill_scripts():
    """Skill の scripts/ を import できるようにする。"""
    p = str(SKILL_DIR / "scripts")
    if p not in sys.path:
        sys.path.insert(0, p)
