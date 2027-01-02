import subprocess
import sys
import unittest
from pathlib import Path


class SceneBackgroundCoverageTests(unittest.TestCase):
    def test_every_scene_gets_background_even_when_merge_drops_locations(self):
        script = Path(__file__).resolve().parent / "pipeline_backgrounds.py"
        res = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=300)
        self.assertEqual(res.returncode, 0, (res.stdout + res.stderr).decode("utf-8", "replace")[-4000:])


if __name__ == "__main__":
    unittest.main()