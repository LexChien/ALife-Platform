"""Run a frozen source suite in isolation and record explicit exclusions."""
import argparse
import faulthandler
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--exclude-module", action="append", default=[])
args = parser.parse_args()
root = args.source.resolve()
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(root))
faulthandler.dump_traceback_later(120, exit=True)


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


with tempfile.TemporaryDirectory(prefix="alife-frozen-suite-") as tmp:
    scratch = Path(tmp)
    shutil.copytree(root / "configs", scratch / "configs")
    shutil.copytree(root / "tests/fixtures", scratch / "tests/fixtures")
    for name in ("models", "model_specs", "third_party", "training"):
        (scratch / name).symlink_to(root / name, target_is_directory=True)
    os.chdir(scratch)
    cases = list(flatten(unittest.defaultTestLoader.discover(str(root / "tests"))))
    excluded = [case.id() for case in cases if case.id().split(".")[0] in args.exclude_module]
    selected = unittest.TestSuite(case for case in cases if case.id() not in excluded)
    with (output / "repair_tests.txt").open("w", encoding="utf-8") as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(selected)
    report = {"source": str(root), "discovered": len(cases), "run": result.testsRun,
              "passed": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
              "failures": len(result.failures), "errors": len(result.errors),
              "skipped": len(result.skipped), "excluded": excluded,
              "scope": "Review repairs; newly added service tests are separately unresolved"}
    (output / "repair_tests.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
faulthandler.cancel_dump_traceback_later()
raise SystemExit(not result.wasSuccessful())
