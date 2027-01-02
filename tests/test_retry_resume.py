import subprocess
import sys
import unittest
from pathlib import Path


class RetryResumeAndActionsTests(unittest.TestCase):
    def test_backend_resume_reuse_cancel_regenerate_delete(self):
        script = Path(__file__).resolve().parent / "pipeline_resume_e2e.py"
        res = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=300)
        self.assertEqual(res.returncode, 0, (res.stdout + res.stderr).decode("utf-8", "replace")[-4000:])

    def test_three_uis_buttons_in_real_browser(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright not installed")
        script = Path(__file__).resolve().parent / "browser_work_actions.py"
        res = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=180)
        out = (res.stdout + res.stderr).decode("utf-8", "replace")
        if "SKIP: local chromium binary not found" in out:
            self.skipTest("local chromium binary not found")
        self.assertEqual(res.returncode, 0, out[-4000:])


if __name__ == "__main__":
    unittest.main()