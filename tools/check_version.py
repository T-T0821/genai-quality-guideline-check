#!/usr/bin/env python3
"""版の表記が揃っているかを確かめる(CI で使う)。

次の3つが同じ版であることを確かめ、食い違えば終了コード 1 で終わる。
  - .claude-plugin/plugin.json の version
  - skills/genai-quality-guideline-check/checklist/checklist.yaml の version(Skill 全体の版。MAINTENANCE.md 参照)
  - CHANGELOG.md の最新の版の見出し(「## 0.8.0」の形。「## 未リリース」は飛ばす)

使い方: python3 tools/check_version.py
"""
import json
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
HEADING_RE = re.compile(r"^##\s+v?(\d+\.\d+\.\d+)\b", re.M)


def versions(root=ROOT):
    plugin = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    checklist = yaml.safe_load((root / "skills" / "genai-quality-guideline-check" / "checklist" / "checklist.yaml")
                               .read_text(encoding="utf-8"))["version"]
    m = HEADING_RE.search((root / "CHANGELOG.md").read_text(encoding="utf-8"))
    return {"plugin.json": str(plugin), "checklist.yaml": str(checklist), "CHANGELOG.md": m.group(1) if m else ""}


def main():
    v = versions()
    for k, x in v.items():
        print(f"{k}: {x or '(見つからない)'}")
    if len(set(v.values())) != 1 or not all(v.values()):
        print("版の表記が揃っていません。MAINTENANCE.md の「バージョンの付け方」に沿って揃えてください。", file=sys.stderr)
        return 1
    print("版の表記は揃っています。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
