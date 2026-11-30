"""Tests for tools/daily_reports.py, the nightly report job: python3 tests/test_daily_reports.py

Only the failure logging is tested here: the job itself runs git, the NAS and a push.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "tools", "daily_reports.py")


def load():
    spec = importlib.util.spec_from_file_location("daily_reports", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FailureLogging(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dr = load()
        self.dr.WORKTREE = Path(self.tmp.name) / "project-sunshine-reports"
        self.logfile = Path(self.tmp.name) / "project-sunshine-reports.log"

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, exc):
        with mock.patch.object(self.dr, "_main", side_effect=exc), mock.patch.object(sys, "argv", ["daily_reports.py"]):
            with self.assertRaises(BaseException):
                self.dr.main()
        return self.logfile.read_text(encoding="utf-8")

    def test_a_systemexit_is_logged(self):
        self.assertIn("ERROR failed: git fetch", self.run_main(SystemExit("failed: git fetch")))

    def test_any_other_error_is_logged(self):
        # A missing hosts file, a full disk, a bug: not only SystemExit.
        log = self.run_main(FileNotFoundError("camera_check.hosts"))
        self.assertIn("ERROR FileNotFoundError", log)
        self.assertIn("camera_check.hosts", log)

    def test_a_clean_exit_logs_no_error(self):
        with mock.patch.object(self.dr, "_main", return_value=None), mock.patch.object(sys, "argv", ["daily_reports.py"]):
            self.dr.main()
        self.assertFalse(self.logfile.exists() and "ERROR" in self.logfile.read_text(encoding="utf-8"))


class Import(unittest.TestCase):
    def test_imports_when_git_fails(self):
        # Finding the main checkout runs git at import time; a failure there must not stop the
        # job before it can log anything.
        real = subprocess.run

        def broken(cmd, *a, **k):
            if cmd[:2] == ["git", "rev-parse"]:
                raise FileNotFoundError("git")
            return real(cmd, *a, **k)

        with mock.patch.object(subprocess, "run", side_effect=broken):
            dr = load()
        self.assertEqual(dr.WORKTREE.name, "project-sunshine-reports")


if __name__ == "__main__":
    unittest.main()
