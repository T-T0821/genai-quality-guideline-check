"""README「判断材料が足りないとき」の保証を確かめる。

- 未レビューの回答だけを根拠に「適合」にすると、render_report.py がエラーで止まり、レポートを作らない
- 差し戻しの回答を根拠にしても止まる
- 承認から1年(既定 365 日)を過ぎた回答は、interview.py plan で再確認(聞き直し)に回る
"""
import datetime
import json
import pathlib
import shutil
import tempfile
import unittest

import yaml

from helpers import EXAMPLES, run_script

import interview  # noqa: E402  (helpers が scripts/ を sys.path に入れる)


def days_ago(n):
    return (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


def approved(reviewed_at):
    return {"answer": "x", "answered_at": reviewed_at,
            "review": {"status": "承認", "reviewer": "品質保証", "reviewed_at": reviewed_at, "comment": ""}}


class CheckResultsTest(unittest.TestCase):
    """interview.check_results: 補足資料を根拠にした判定の規則。"""

    def sup(self, status):
        return {"answers": {"Q-OPS-03": {"review": {"status": status}}}, "inferred_spec": {}}

    def test_unreviewed_answer_cannot_make_conformity(self):
        errors = interview.check_results(
            [{"id": "S-05", "judgement": "適合", "source": "補足資料 Q-OPS-03"}], self.sup("未レビュー"))
        self.assertEqual(len(errors), 1)
        self.assertIn("未レビュー", errors[0])

    def test_unreviewed_answer_allows_partial(self):
        errors = interview.check_results(
            [{"id": "S-05", "judgement": "一部適合", "source": "補足資料 Q-OPS-03"}], self.sup("未レビュー"))
        self.assertEqual(errors, [])

    def test_rejected_answer_cannot_be_evidence(self):
        errors = interview.check_results(
            [{"id": "S-05", "judgement": "一部適合", "source": "補足資料 Q-OPS-03"}], self.sup("差し戻し"))
        self.assertEqual(len(errors), 1)
        self.assertIn("差し戻し", errors[0])

    def test_approved_answer_can_make_conformity(self):
        errors = interview.check_results(
            [{"id": "S-05", "judgement": "適合", "evidence_quote": "Q-OPS-03 の回答"}], self.sup("承認"))
        self.assertEqual(errors, [])

    def test_unknown_reference_is_error(self):
        errors = interview.check_results(
            [{"id": "S-05", "judgement": "適合", "source": "補足資料 Q-REQ-01"}], self.sup("承認"))
        self.assertEqual(len(errors), 1)
        self.assertIn("補足資料にない", errors[0])

    def test_inferred_spec_follows_same_rule(self):
        sup = {"answers": {}, "inferred_spec": {"SPEC-03": {"review": {"status": "未レビュー"}}}}
        errors = interview.check_results([{"id": "OF-01", "judgement": "適合", "source": "SPEC-03"}], sup)
        self.assertEqual(len(errors), 1)


class RenderReportRefusesUnreviewedTest(unittest.TestCase):
    """render_report.py --supplement が、規則に反する判定 JSON でレポートを作らずに止まる。"""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        shutil.copy(EXAMPLES / "workspace" / "results.json", self.tmp / "results.json")
        shutil.copy(EXAMPLES / "workspace" / "supplement.yaml", self.tmp / "supplement.yaml")
        self.data = json.loads((self.tmp / "results.json").read_text(encoding="utf-8"))

    def render(self):
        (self.tmp / "results.json").write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        return run_script("render_report.py", "--results", self.tmp / "results.json",
                          "--supplement", self.tmp / "supplement.yaml",
                          "--html", self.tmp / "report.html", "--md", self.tmp / "report.md")

    def result(self, iid):
        return next(r for r in self.data["results"] if r["id"] == iid)

    def test_sample_workspace_renders(self):
        p = self.render()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.tmp / "report.html").exists())

    def test_conformity_from_unreviewed_answer_is_refused(self):
        r = self.result("P-16")                       # サンプルでは未レビューの Q-DAT-01 を根拠に「一部適合」
        self.assertIn("Q-DAT-01", r["source"])
        r["judgement"] = "適合"
        p = self.render()
        self.assertEqual(p.returncode, 1)
        self.assertIn("未レビューの回答", p.stderr)
        self.assertFalse((self.tmp / "report.html").exists())
        self.assertFalse((self.tmp / "report.md").exists())

    def test_rejected_answer_is_refused(self):
        r = self.result("P-16")
        r["source"] = "補足資料 Q-OPS-03"             # サンプルでは差し戻し
        p = self.render()
        self.assertEqual(p.returncode, 1)
        self.assertIn("差し戻し", p.stderr)
        self.assertFalse((self.tmp / "report.html").exists())

    def test_unjudged_item_is_refused(self):
        self.data["results"][0]["judgement"] = ""
        p = self.render()
        self.assertEqual(p.returncode, 1)
        self.assertIn("未記入", p.stderr)


class ApprovalExpiryTest(unittest.TestCase):
    """承認から既定 365 日を過ぎた回答は再確認に回る。"""

    def test_entry_state(self):
        self.assertEqual(interview.entry_state(approved(days_ago(30)), 365), "承認")
        self.assertEqual(interview.entry_state(approved(days_ago(365)), 365), "承認")
        self.assertEqual(interview.entry_state(approved(days_ago(366)), 365), "承認(要再確認)")
        self.assertEqual(interview.entry_state(approved(days_ago(800)), 0), "承認")   # 0 は無期限

    def test_entry_state_falls_back_to_answered_at(self):
        e = approved(days_ago(400))
        e["review"]["reviewed_at"] = ""
        self.assertEqual(interview.entry_state(e, 365), "承認(要再確認)")

    def plan(self, reviewed_at):
        _, questions, _ = interview.load_bank()
        qid = "Q-LLM-02"
        item = questions[qid]["items"][0]
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "results.json").write_text(json.dumps(
                {"system": {}, "results": [{"id": item, "judgement": "証跡なし"}]}), encoding="utf-8")
            (d / "supplement.yaml").write_text(yaml.safe_dump(
                {"version": 1, "system": "t", "answers": {qid: approved(reviewed_at)}, "inferred_spec": {}},
                allow_unicode=True), encoding="utf-8")
            p = run_script("interview.py", "plan", "--results", d / "results.json",
                           "--supplement", d / "supplement.yaml", "--out", d / "plan.json")
            self.assertEqual(p.returncode, 0, p.stderr)
            return qid, json.loads((d / "plan.json").read_text(encoding="utf-8"))

    def test_plan_asks_again_after_one_year(self):
        qid, plan = self.plan(days_ago(400))
        asked = {r["qid"]: r["state"] for r in plan["ask"]}
        self.assertEqual(asked.get(qid), "承認(要再確認)")
        self.assertNotIn(qid, [r["qid"] for r in plan["approved"]])

    def test_plan_reuses_recent_approval(self):
        qid, plan = self.plan(days_ago(10))
        self.assertIn(qid, [r["qid"] for r in plan["approved"]])
        self.assertNotIn(qid, [r["qid"] for r in plan["ask"]])


if __name__ == "__main__":
    unittest.main()
