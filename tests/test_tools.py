"""CI で使う確認スクリプト(check_coverage.py、tools/check_version.py)を確かめる。"""
import json
import pathlib
import shutil
import tempfile
import unittest

from helpers import ROOT, run_script

import check_version  # noqa: E402


class CheckVersionTest(unittest.TestCase):
    def make_root(self, plugin, checklist, changelog):
        d = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        (d / ".claude-plugin").mkdir()
        (d / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": plugin}), encoding="utf-8")
        cl = d / "skills" / "genai-quality-guideline-check" / "checklist"
        cl.mkdir(parents=True)
        (cl / "checklist.yaml").write_text(f"version: {checklist}\nitems: []\n", encoding="utf-8")
        (d / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
        return d

    def test_repository_versions_match(self):
        v = check_version.versions(ROOT)
        self.assertEqual(len(set(v.values())), 1, v)

    def test_unreleased_heading_is_skipped(self):
        d = self.make_root("0.8.0", "0.8.0", "# 変更履歴\n\n## 未リリース\n- x\n\n## 0.8.0\n- y\n")
        self.assertEqual(set(check_version.versions(d).values()), {"0.8.0"})

    def test_mismatch_is_detected(self):
        d = self.make_root("0.8.1", "0.8.0", "# 変更履歴\n\n## 0.8.0\n")
        self.assertEqual(len(set(check_version.versions(d).values())), 2)


class CheckCoverageTest(unittest.TestCase):
    def test_matrix_fully_covered(self):
        p = run_script("check_coverage.py")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("0 個なし", p.stdout)


if __name__ == "__main__":
    unittest.main()
