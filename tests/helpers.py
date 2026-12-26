"""単体テストの共通部品。標準ライブラリの unittest と PyYAML だけを使う。

実行: python3 -m unittest discover -s tests -v
"""
import contextlib
import io
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "genai-quality-guideline-check"
SCRIPTS = SKILL_DIR / "scripts"
EXAMPLES = SKILL_DIR / "examples"
EVALS = ROOT / "evals"

for p in (SCRIPTS, EVALS, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def run_script(script, *args, cwd=None):
    """Skill のスクリプトを別プロセスで実行し、CompletedProcess を返す。"""
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True, cwd=cwd or ROOT)


def finish_quietly(grader):
    """採点スクリプトの Grader.finish() を、出力を捨てて呼ぶ。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = grader.finish()
    return code, buf.getvalue()
