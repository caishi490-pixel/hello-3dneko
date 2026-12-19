# SPDX-License-Identifier: Apache-2.0
"""The offline CLI contract runs without Blender. Integration uses independent workers."""

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pipeline.config import DEFAULT_BLENDER_EXE, REPO_ROOT, require_blender
from pipeline.hair_trio import commands, run


def invoke(*args):
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "run_pipeline.py"), "hair-trio", *map(str, args)],
        cwd=REPO_ROOT, capture_output=True, encoding="utf-8", errors="replace", timeout=180,
    )


class TrioContract(unittest.TestCase):
    def test_dry_run_does_not_need_blender_or_create_files(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "nape study"
            result = invoke("--out", folder, "--dry-run", "--blender", "not-installed")
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan["status"], "dry_run")
            first, second = plan["commands"]
            self.assertIn("--factory-startup", first)
            self.assertEqual(first[-2:], [str(folder / "trio.blend"), "78"])
            self.assertLess(second.index("--disable-autoexec"), second.index(str(folder / "trio.blend")))
            self.assertEqual(second[-1], str(folder / "audit.json"))
            self.assertFalse(folder.exists())

    def test_only_supported_presets(self):
        for preset in (-1, 81, "0.5"):
            with self.subTest(preset=preset):
                result = invoke("--out", "unused", "--preset", preset, "--dry-run")
                self.assertEqual(result.returncode, 2)
        self.assertEqual(commands("blender", Path("demo"), 0)[0][-1], "0")

    def test_existing_directory_is_never_reused(self):
        with TemporaryDirectory() as tmp:
            sentinel = Path(tmp) / "trio.blend"
            sentinel.write_bytes(b"keep")
            result = invoke("--out", tmp, "--blender", sys.executable)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_zero_exit_cannot_hide_a_failed_or_stale_report(self):
        import argparse

        for passed, sha in ((False, hashlib.sha256(b"fixture").hexdigest()), (True, "wrong")):
            with self.subTest(passed=passed), TemporaryDirectory() as tmp:
                directory = Path(tmp) / "out"
                args = argparse.Namespace(out=directory, blender=sys.executable, preset=78, dry_run=False)

                def worker(cmd, **kwargs):
                    if cmd[-1] == "78":
                        (directory / "trio.blend").write_bytes(b"fixture")
                    else:
                        report = {"passed": passed, "sha256": sha, "preset": 78}
                        (directory / "audit.json").write_text(json.dumps(report), encoding="utf-8")
                    return subprocess.CompletedProcess(cmd, 0)

                with patch("pipeline.hair_trio.subprocess.run", side_effect=worker):
                    self.assertNotEqual(run(args), 0)


class TrioReadback(unittest.TestCase):
    def test_blender_fixture(self):
        try:
            blender = require_blender(DEFAULT_BLENDER_EXE)
        except FileNotFoundError as exc:
            self.skipTest(str(exc))
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "new trio"
            result = invoke("--out", directory, "--blender", blender)
            self.assertEqual(result.returncode, 0, result.stdout[-1200:] + result.stderr[-1200:])
            report = json.loads((directory / "audit.json").read_text(encoding="utf-8"))
            self.assertTrue(report["passed"])
            self.assertEqual(report["sha256"], hashlib.sha256((directory / "trio.blend").read_bytes()).hexdigest())
            self.assertEqual(report["parameters_mm"], [4, 5, 3, -3])
            self.assertEqual(report["topology"]["quads"], 1293)
            self.assertEqual(report["sliders"], {"opening": 121, "shaping": 125})
            self.assertEqual(report["uv"]["overlap_pairs"], 0)
            for name, count in (("clip", 769), ("grid", 891)):
                check = report[name]
                self.assertEqual(check["samples"], count)
                self.assertTrue(check["muted_collar_contacts"], "Control must reproduce contact")
                self.assertEqual(check["corrected_failures"], [])
                self.assertLess(check["reset_mm"], .001)


if __name__ == "__main__":
    unittest.main()
