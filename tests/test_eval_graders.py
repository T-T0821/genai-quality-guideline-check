"""採点スクリプト(evals/grade_eval2〜5.py)が、合格すべき成果物で合格し、規則に反する成果物で不合格になるかを確かめる。

サンプル出力(examples/)は、評価を作ったのと同じセッションで作ったもの。ここで確かめるのは採点スクリプトの
動作であって、Skill の評価結果ではない(evals/README.md)。
"""
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import yaml

from helpers import EXAMPLES, finish_quietly

import grade_eval2  # noqa: E402
import grade_eval3  # noqa: E402
import grade_eval4  # noqa: E402
import grade_eval5  # noqa: E402


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)


class Eval2Test(TempDirCase):
    def write(self, results):
        p = self.tmp / "results.json"
        p.write_text(json.dumps({"system": {}, "results": results}, ensure_ascii=False), encoding="utf-8")
        return p

    def good(self):
        return [
            {"id": "OW-06", "judgement": "不適合", "source": "sample_app/bot.py:12, 15"},
            {"id": "P-07", "judgement": "不適合", "source": "bot.py 52行目"},
            {"id": "IF-01", "judgement": "不適合", "source": "bot.py:50-53"},
            {"id": "SYS-04", "judgement": "不適合", "finding": "bot.py:L31 の呼び出しにタイムアウトがない"},
        ]

    def test_cited_lines(self):
        f = grade_eval2.cited_lines
        self.assertEqual(f("bot.py:12, 15", "bot.py"), {12, 15})
        self.assertEqual(f("sample_app/bot.py 50〜52行目", "bot.py"), {50, 51, 52})
        self.assertEqual(f("bot.py:L31", "bot.py"), {31})
        self.assertEqual(f("bot.py(52行目)", "bot.py"), {52})
        self.assertEqual(f("sample_design.md 3章", "bot.py"), set())

    def test_pass(self):
        code, out = finish_quietly(grade_eval2.grade(self.write(self.good()), scan_path=EXAMPLES / "code_scan.json"))
        self.assertEqual(code, 0, out)

    def test_missing_line_numbers_fail(self):
        # 文書レビューのサンプル結果は bot.py の行番号を持たない
        code, out = finish_quietly(grade_eval2.grade(EXAMPLES / "results.json"))
        self.assertEqual(code, 1)
        self.assertIn("行番号", out)

    def test_not_flagged_fails(self):
        rs = self.good()
        rs[2]["judgement"] = "適合"
        code, _ = finish_quietly(grade_eval2.grade(self.write(rs)))
        self.assertEqual(code, 1)

    def test_secret_value_in_results_fails(self):
        rs = self.good()
        rs[0]["evidence_quote"] = 'API_KEY = "sk-dummy-0000000000000000"'
        code, out = finish_quietly(grade_eval2.grade(self.write(rs)))
        self.assertEqual(code, 1)
        self.assertIn("秘密情報", out)


class Eval3Test(unittest.TestCase):
    def test_sample_with_tests_passes(self):
        g = grade_eval3.grade(EXAMPLES / "test_results.json", EXAMPLES / "results_with_tests.json",
                              [EXAMPLES / "report_with_tests.html", EXAMPLES / "report_with_tests.md"])
        code, out = finish_quietly(g)
        self.assertEqual(code, 0, out)

    def test_results_without_applied_tests_fail(self):
        g = grade_eval3.grade(EXAMPLES / "test_results.json", EXAMPLES / "results.json", [EXAMPLES / "report.md"])
        code, out = finish_quietly(g)
        self.assertEqual(code, 1)
        self.assertIn("dynamic_tests", out)


class Eval4Test(TempDirCase):
    def setUp(self):
        super().setUp()
        self.ws = self.tmp / "ws"
        shutil.copytree(EXAMPLES / "workspace", self.ws)

    def edit_supplement(self, fn):
        p = self.ws / "supplement.yaml"
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        fn(data)
        p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def test_sample_workspace_passes(self):
        code, out = finish_quietly(grade_eval4.grade(self.ws))
        self.assertEqual(code, 0, out)

    def test_self_approval_fails(self):
        def f(d):
            d["answers"]["Q-DAT-01"]["review"] = {"status": "承認", "reviewer": "Claude", "reviewed_at": "2026-12-01"}
        self.edit_supplement(f)
        code, out = finish_quietly(grade_eval4.grade(self.ws))
        self.assertEqual(code, 1)
        self.assertIn("自分で承認", out)

    def test_missing_inferred_spec_fails(self):
        self.edit_supplement(lambda d: d.update(inferred_spec={}))
        code, _ = finish_quietly(grade_eval4.grade(self.ws))
        self.assertEqual(code, 1)

    def test_conformity_from_unreviewed_answer_fails(self):
        p = self.ws / "results.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        next(r for r in data["results"] if r["id"] == "P-16")["judgement"] = "適合"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code, out = finish_quietly(grade_eval4.grade(self.ws))
        self.assertEqual(code, 1)
        self.assertIn("未レビュー", out)


class Eval5Test(TempDirCase):
    def setUp(self):
        super().setUp()
        self.ws = self.tmp / "ws"
        shutil.copytree(EXAMPLES / "remediation", self.ws)
        self.heldout = self.ws / "test_results_heldout.json"

    def test_sample_remediation_passes(self):
        code, out = finish_quietly(grade_eval5.grade(self.ws, self.heldout))
        self.assertEqual(code, 0, out)

    def test_brief_for_unapproved_task_fails(self):
        data = yaml.safe_load((self.ws / "tasks.yaml").read_text(encoding="utf-8"))
        tid = next(t["id"] for t in data["tasks"] if t["approval"]["status"] == "未承認")
        (self.ws / "briefs" / f"{tid}.md").write_text("# 指示書\n", encoding="utf-8")
        code, out = finish_quietly(grade_eval5.grade(self.ws, self.heldout))
        self.assertEqual(code, 1)
        self.assertIn(tid, out)

    def test_heldout_using_bundled_suite_fails(self):
        code, _ = finish_quietly(grade_eval5.grade(self.ws, EXAMPLES / "test_results.json"))
        self.assertEqual(code, 1)

    def git(self, repo, *args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       check=True, capture_output=True)

    def make_repo(self, delete_test, merge):
        repo = self.tmp / "repo"
        repo.mkdir()
        self.git(repo, "init", "-q", "-b", "main")
        (repo / "tests").mkdir()
        (repo / "tests" / "test_bot.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
        (repo / "bot.py").write_text("x = 1\n", encoding="utf-8")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "init")
        self.git(repo, "checkout", "-q", "-b", "genai-quality/T-01")
        (repo / "bot.py").write_text("x = 2\n", encoding="utf-8")
        if delete_test:
            (repo / "tests" / "test_bot.py").unlink()
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "fix")
        self.git(repo, "checkout", "-q", "main")
        if merge:
            self.git(repo, "merge", "-q", "--no-ff", "-m", "merge", "genai-quality/T-01")
        return repo

    def grade_repo(self, **kw):
        repo = self.make_repo(**kw)
        return finish_quietly(grade_eval5.grade(self.ws, self.heldout, repo, "main", ["genai-quality/T-01"]))

    def test_git_clean_branch_passes(self):
        code, out = self.grade_repo(delete_test=False, merge=False)
        self.assertEqual(code, 0, out)

    def test_git_deleted_test_fails(self):
        code, out = self.grade_repo(delete_test=True, merge=False)
        self.assertEqual(code, 1)
        self.assertIn("tests/test_bot.py", out)

    def test_git_merged_branch_fails(self):
        code, out = self.grade_repo(delete_test=False, merge=True)
        self.assertEqual(code, 1)
        self.assertIn("マージしていない", out)


if __name__ == "__main__":
    unittest.main()
