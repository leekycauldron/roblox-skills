#!/usr/bin/env python3
"""Run the whole test suite and record the actual results.

  python tests/run_tests.py            run everything, print a summary
  python tests/run_tests.py --record   also rewrite tests/VALIDATION_RESULTS.md from this run

The results file is only ever written from a real run on this machine.
"""
import datetime as dt
import io
import os
import platform
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))


class Recorder(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rows = []
        self._t = 0.0

    def startTest(self, test):
        self._t = time.time()
        super().startTest(test)

    def _row(self, test, outcome):
        self.rows.append((test.__class__.__name__, test._testMethodName, outcome, time.time() - self._t))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._row(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._row(test, "FAIL")

    def addError(self, test, err):
        super().addError(test, err)
        self._row(test, "ERROR")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._row(test, "skip")


def main():
    record = "--record" in sys.argv
    suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
    stream = io.StringIO()
    t0 = time.time()
    result = unittest.TextTestRunner(stream=stream, verbosity=1, resultclass=Recorder).run(suite)
    elapsed = time.time() - t0
    out = stream.getvalue()
    passed = sum(1 for r in result.rows if r[2] == "pass")
    print(out[-3000:] if not result.wasSuccessful() else "")
    print("%d tests: %d passed, %d failed, %d errors, %d skipped in %.1fs"
          % (result.testsRun, passed, len(result.failures), len(result.errors), len(result.skipped), elapsed))
    if record:
        lines = ["# Validation results", "",
                 "Written by `python tests/run_tests.py --record` from an actual run. Do not edit by hand; re-run to refresh.", "",
                 "- Date: %s" % dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "- Python: %s on %s" % (platform.python_version(), platform.platform()),
                 "- Result: **%d tests, %d passed, %d failed, %d errors, %d skipped** in %.1f s"
                 % (result.testsRun, passed, len(result.failures), len(result.errors), len(result.skipped), elapsed), ""]
        groups = {}
        for cls, name, outcome, secs in result.rows:
            groups.setdefault(cls, []).append((name, outcome, secs))
        for cls in sorted(groups):
            lines += ["## %s" % cls, "", "| Test | Result | Seconds |", "|---|---|---|"]
            for name, outcome, secs in groups[cls]:
                lines.append("| %s | %s | %.2f |" % (name, outcome, secs))
            lines.append("")
        if not result.wasSuccessful():
            lines += ["## Failure output", "", "```", out[-6000:], "```", ""]
        with open(os.path.join(HERE, "VALIDATION_RESULTS.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print("recorded to tests/VALIDATION_RESULTS.md")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
