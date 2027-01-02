import subprocess
import sys
import unittest
from pathlib import Path


class UnlimitedTracksTests(unittest.TestCase):
    def test_lane_count_and_non_destructive_node_tests(self):
        script = Path(__file__).resolve().parent / "tracks_unlimited.cjs"
        res = subprocess.run(["node", "--test", str(script)], cwd=str(Path(__file__).resolve().parents[1]), capture_output=True, timeout=60)
        self.assertEqual(res.returncode, 0, (res.stdout + res.stderr).decode("utf-8", "replace"))

    def test_multi_character_reader_and_studio_cg_browser(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright not installed")
        script = Path(__file__).resolve().parent / "browser_tracks_unlimited.py"
        res = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=180)
        self.assertEqual(res.returncode, 0, (res.stdout + res.stderr).decode("utf-8", "replace")[-3000:])


if __name__ == "__main__":
    unittest.main()
