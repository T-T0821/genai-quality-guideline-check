"""README「改善」の保証を確かめる。

- タスクは「未承認」で作られ、Claude が自動で承認しない
- 未承認のタスクには指示書を作らない
- 未承認のタスクは修正(修正中・修正済)に進めない
- 承認・見送りには、承認した人(と見送りの理由)が要る
"""
import pathlib
import shutil
import tempfile
import unittest

import yaml

from helpers import EXAMPLES, run_script


class RemediationApprovalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.tasks = self.tmp / "tasks.yaml"
        shutil.copy(EXAMPLES / "remediation" / "tasks.yaml", self.tasks)
        data = yaml.safe_load(self.tasks.read_text(encoding="utf-8"))
        self.unapproved = next(t["id"] for t in data["tasks"]
                               if t["type"] == "code" and t["approval"]["status"] == "未承認")

    def task(self, tid):
        data = yaml.safe_load(self.tasks.read_text(encoding="utf-8"))
        return next(t for t in data["tasks"] if t["id"] == tid)

    def brief(self, tid):
        return run_script("remediation.py", "brief", "--tasks", self.tasks, "--task", tid,
                          "--out-dir", self.tmp / "briefs", "--skill-dir-label", "<skill_dir>")

    def test_new_tasks_start_unapproved(self):
        p = run_script("remediation.py", "tasks", "--results", EXAMPLES / "results_with_tests.json",
                       "--out", self.tmp / "new_tasks.yaml")
        self.assertEqual(p.returncode, 0, p.stderr)
        data = yaml.safe_load((self.tmp / "new_tasks.yaml").read_text(encoding="utf-8"))
        self.assertTrue(data["tasks"])
        self.assertEqual({t["approval"]["status"] for t in data["tasks"]}, {"未承認"})
        self.assertEqual({t["status"] for t in data["tasks"]}, {"未着手"})

    def test_brief_rejects_unapproved_task(self):
        p = self.brief(self.unapproved)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("未承認のため指示書を作りません", p.stdout)
        self.assertFalse((self.tmp / "briefs" / f"{self.unapproved}.md").exists())
        t = self.task(self.unapproved)
        self.assertEqual(t["status"], "未着手")
        self.assertEqual(t["brief"], "")

    def test_update_rejects_fixing_unapproved_task(self):
        for status in ("修正中", "修正済"):
            p = run_script("remediation.py", "update", "--tasks", self.tasks, "--task", self.unapproved,
                           "--status", status)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("承認されていない", p.stderr)
            self.assertEqual(self.task(self.unapproved)["status"], "未着手")

    def test_approve_requires_approver(self):
        p = run_script("remediation.py", "approve", "--tasks", self.tasks, "--task", self.unapproved)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.task(self.unapproved)["approval"]["status"], "未承認")

    def test_skip_requires_reason(self):
        p = run_script("remediation.py", "approve", "--tasks", self.tasks, "--task", self.unapproved,
                       "--approver", "開発リーダー", "--skip")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.task(self.unapproved)["approval"]["status"], "未承認")

    def test_brief_after_human_approval(self):
        p = run_script("remediation.py", "approve", "--tasks", self.tasks, "--task", self.unapproved,
                       "--approver", "開発リーダー")
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.brief(self.unapproved)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.tmp / "briefs" / f"{self.unapproved}.md").exists())
        t = self.task(self.unapproved)
        self.assertEqual(t["approval"]["approver"], "開発リーダー")
        self.assertEqual(t["status"], "指示書作成済")
        p = run_script("remediation.py", "update", "--tasks", self.tasks, "--task", self.unapproved,
                       "--status", "修正中")
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
