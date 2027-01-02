"""Test results as evidence: which scenarios do real JUnit files prove, and which files count (design 7).

The files in data/results were written by pytest 9, Jest 30 with jest-junit, Go 1.27 with gotestsum, and Maven with
Surefire, from the same set of tests; only output and machine details are removed.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import support

from ayuna_specmaker.evidence.results import (
    GAPS,
    Case,
    check_outcomes,
    gate_command,
    not_ignored,
    read_results,
    scenario_outcomes,
    stamp,
)
from ayuna_specmaker.model.workspace import Workspace

DATA = Path(__file__).resolve().parent / "data/results"
LINKS = " (files behind a link don't count)"
NEW: dict = {}               # nothing was there before the run


class RealTools(unittest.TestCase):
    IDS = tuple(f"EXP-01.{n}" for n in range(1, 11))
    # 4 is only named in a `covers:` comment, 9 only in a group
    SAME = ("passed", "skipped", "failed", "missing", "failed", "failed", "passed", "missing", "missing", "passed")

    def outcomes(self, pattern: str) -> tuple:
        r = read_results(DATA, pattern, NEW)
        self.assertEqual((r.old, [x[:16] for x in r.problems]), ([], ["3 test(s) failed"]))
        return tuple(scenario_outcomes(self.IDS, r.cases).values())

    def but(self, **changed: str) -> tuple:
        return tuple(changed.get(f"n{n}", o) for n, o in enumerate(self.SAME, 1))

    def test_pytest(self) -> None:
        self.assertEqual(self.outcomes("pytest.xml"), self.but(n8="skipped"))       # an expected failure

    def test_jest(self) -> None:
        # its names include the group, and it reports `test.todo` as passed: specmaker's reporter fails such a run
        self.assertEqual(self.outcomes("jest.xml"), self.but(n8="passed", n9="passed"))
        r = read_results(DATA, "jest.xml", NEW)
        self.assertEqual(check_outcomes(["EXP-01.1 joins values "], r.cases), {"EXP-01.1 joins values": "passed"})

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_reporter_for_jest(self) -> None:
        script = """const R = require(process.argv[1]); const r = new R();
            r.onRunComplete({}, {testResults: [{testResults: JSON.parse(process.argv[2])}]});
            console.log(r.getLastError() ? "fails" : "passes");"""
        for tests, want in (('[{"status":"passed","fullName":"a"}]', "passes"), ('[{"status":"todo","fullName":"b c"}]', "fails"),
                            ('[{"status":"passed","fullName":"b c","failing":true}]', "fails"), ("[]", "passes")):
            p = subprocess.run(["node", "-e", script, str(support.PACKAGE / "templates/jest-no-false-pass.cjs"), tests],
                               capture_output=True, text=True, check=True)
            self.assertEqual((p.stdout.strip(), "b c" in p.stderr), (want, want == "fails"), tests)

    def test_go(self) -> None:
        self.assertEqual(self.outcomes("go.xml"), self.but(n6="missing", n9="passed"))  # no setup; subtests carry the group

    def test_maven(self) -> None:
        self.assertEqual(self.outcomes("maven-[es]*.xml"), self.SAME)               # 8 is only a display name


class Reading(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-results-"))
        self.addCleanup(shutil.rmtree, self.tmp)

    def write(self, name: str, text: str | bytes) -> Path:
        f = self.tmp / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text if isinstance(text, bytes) else text.encode())
        return f

    def test_files_of_an_earlier_run_are_ignored_and_listed(self) -> None:
        shutil.copy(DATA / "maven-old.xml", self.tmp / "TEST-old.xml")
        shutil.copy(DATA / "maven-setup.xml", self.tmp / "TEST-again.xml")
        before = stamp(self.tmp, "TEST-*.xml")
        self.assertEqual(read_results(self.tmp, "TEST-*.xml", before).problems, ["the run wrote no results to TEST-*.xml" + LINKS])
        again = self.tmp / "TEST-again.xml"
        os.utime(again, ns=(1, again.stat().st_mtime_ns + 1))         # the same content, written by the new run
        shutil.copy2(DATA / "maven-export.xml", self.tmp / "TEST-new.xml")      # new here, even with an older time
        r = read_results(self.tmp, "TEST-*.xml", before)
        self.assertEqual((r.old, [x[:16] for x in r.problems]), (["TEST-old.xml"], ["3 test(s) failed"]))
        self.assertEqual(scenario_outcomes(["EXP-01.11", "EXP-01.6", "EXP-01.1"], r.cases),
                         {"EXP-01.11": "missing", "EXP-01.6": "failed", "EXP-01.1": "passed"})
        self.assertEqual(read_results(self.tmp, "none.xml", NEW).problems, ["the run wrote no results to none.xml" + LINKS])

    def test_what_cannot_be_read_fails(self) -> None:
        ok = "<testsuite><testcase name='AUTH-01.1'/></testsuite>"
        many = "".join(f"<!ENTITY a{i} '{f'&a{i - 1};' * 10}'>" for i in range(1, 10))      # grows to gigabytes, if anything reads it
        doctype = "a DOCTYPE isn't allowed"
        for text, why in ((f"<!DOCTYPE x [<!ENTITY a0 'lol'>{many}]><testsuite>&a9;</testsuite>", doctype),
                          ("<!DOCTYPE x SYSTEM 'file:///etc/hostname'>" + ok, doctype),
                          ("<!DOCTYPE x [<!ENTITY a SYSTEM 'file:///etc/hostname'>]><testsuite>&a;</testsuite>", doctype),
                          ("<testsuite>&a;</testsuite>", "undefined entity"),
                          ("<!DOCTYPE x [<!ENTITY a 'b'>]>" + ok, doctype), ("<!DOCTYPE x>" + ok, doctype),
                          ("", "ParseError"), (ok[:-3], "ParseError"), ("<html/>", "starts with <html>"),
                          (b"\xff\xfe\x00", "ParseError"), ("<?xml version='1.0' encoding='nope'?>" + ok, "can't be read")):
            self.write("r.xml", text)
            r = read_results(self.tmp, "r.xml", NEW)
            self.assertEqual(r.cases, [], text)
            self.assertEqual(len(r.problems), 1, text)
            self.assertIn(why, r.problems[0])
        with (self.tmp / "r.xml").open("wb") as f:
            f.truncate(50_000_001)
        self.assertEqual(read_results(self.tmp, "r.xml", NEW).problems, ["r.xml is larger than 50 MB"])

    def test_paths_stay_in_the_folder(self) -> None:
        self.write("r.xml", "<testsuite/>")
        (self.tmp / "sub").mkdir()
        for pattern in ("../r.xml", str(self.tmp / "r.xml"), "a/../../r.xml"):
            self.assertIn("must be a path inside", read_results(self.tmp / "sub", pattern, NEW).problems[0])
            self.assertEqual(stamp(self.tmp / "sub", pattern), NEW)
        for pattern, why in (("", "inside"), (".", "inside"), ("build/**.xml", "stand alone"), ("a**b", "stand alone"), ("***", "stand alone")):
            self.assertIn(why, read_results(self.tmp, pattern, NEW).problems[0])
            self.assertEqual(stamp(self.tmp, pattern), NEW)

    def test_which_files_a_glob_names(self) -> None:
        self.write("build/a/r.xml", "<testsuite/>")
        self.write("build/s.xml", "<testsuite/>")
        (self.tmp / "build/dir.xml").mkdir()
        (self.tmp / "build/link.xml").symlink_to(self.tmp / "build/s.xml")               # could be an earlier run
        for pattern, want in (("build/**", ["r.xml", "s.xml"]), ("build/**/*.xml", ["r.xml", "s.xml"]), ("build/*.xml", ["s.xml"])):
            self.assertEqual(sorted(f.name for f in stamp(self.tmp, pattern)), want, pattern)

    def test_a_file_replaced_by_one_of_the_same_time_and_size_is_new(self) -> None:
        f = self.write("r.xml", "<testsuite/>")
        before = stamp(self.tmp, "r.xml")
        shutil.copy2(f, self.tmp / "other")
        (self.tmp / "other").replace(f)
        self.assertEqual(read_results(self.tmp, "r.xml", before).old, [])

    def test_results_behind_a_link_do_not_count(self) -> None:
        self.write("out/opt/a/r.xml", "<testsuite><testcase name='A-1.1'/></testsuite>")
        (self.tmp / "logs").symlink_to("out/opt")
        for pattern in ("logs/a/r.xml", "logs/**/*.xml", "log*/a/*.xml", "logs/**"):
            r = read_results(self.tmp, pattern, NEW)
            self.assertEqual((r.cases, len(r.problems)), ([], 1), pattern)
            self.assertIn("behind a link", r.problems[0])
        (self.tmp.parent / (self.tmp.name + "-link")).symlink_to(self.tmp)               # the gate's folder may be one
        self.addCleanup((self.tmp.parent / (self.tmp.name + "-link")).unlink)
        r = read_results(self.tmp.parent / (self.tmp.name + "-link"), "out/opt/a/r.xml", NEW)
        self.assertEqual((len(r.cases), r.problems), (1, []))

    @unittest.skipIf(os.geteuid() == 0, "root may read everything")
    def test_a_file_without_permission(self) -> None:
        self.write("r.xml", "<testsuite/>").chmod(0)
        self.assertIn("PermissionError", read_results(self.tmp, "r.xml", NEW).problems[0])

    def test_outcomes_in_attributes_and_namespaces(self) -> None:
        self.write("r.xml", "<testsuites xmlns='urn:x'><testsuite><testsuite><testcase name='a' status='notrun'/>"
                   "<testcase name='b' status='run' result='completed'/><testcase name='c' status='fail'/>"
                   "<testcase name='d'><flakyFailure/></testcase><testcase><error/></testcase></testsuite></testsuite></testsuites>")
        self.assertEqual([(c.name, c.outcome) for c in read_results(self.tmp, "*.xml", NEW).cases],
                         [("a", "skipped"), ("b", "passed"), ("c", "failed"), ("d", "passed"), ("", "failed")])
        for tag in ("skipped", "disabled", "ignored", "notrun", "suppressed"):
            self.write("r.xml", f"<testsuite><testcase name='a'><{tag}/></testcase></testsuite>")
            self.assertEqual(read_results(self.tmp, "r.xml", NEW).cases[0].outcome, "skipped", tag)
        for value, want in (("Passed", "passed"), ("success", "passed"), ("", "passed"), ("pass", "passed"), (" ok ", "passed"),
                            ("successful", "passed"), ("errored", "failed"), ("broken", "failed"), ("Failed", "failed"), ("error", "failed"),
                            ("disabled", "skipped"), ("ignored", "skipped"), ("suppressed", "skipped"), ("Inconclusive", "skipped"),
                            ("timeout", "skipped"), ("anything", "skipped")):
            for key in ("status", "result"):
                self.write("r.xml", f"<testsuite><testcase name='a' {key}='{value}'/></testsuite>")
                self.assertEqual(read_results(self.tmp, "r.xml", NEW).cases[0].outcome, want, f"{key}={value}")

    def test_which_name_belongs_to_which_scenario(self) -> None:
        ids = ["AUTH-01.1", "AUTH-01.10", "AUTH-011.1", "B-01.1", "A1B-01.1"]
        for name, want in (("AUTH-01.1 x", ids[:1]), ("test_AUTH_01_1", ids[:1]), ("TestAUTH_01_1", ids[:1]), ("AUTH-01.10", ids[1:2]),
                           ("AUTH_01_10_x", ids[1:2]), ("AUTH-01.1 and AUTH-01.10", ids[:2]), ("XAUTH-01.1", []), ("AUTH-01.100", []),
                           ("AUTH-011.1", ids[2:3]), ("A1B-01.1", ids[4:]), ("1B-01.1", []), ("auth_01_1", []), ("AUTH-01", []), ("AUTH-01-1", []), ("t[AUTH-01.1]", ids[:1])):
            got = scenario_outcomes(ids, [Case(name, "passed", "r")])
            self.assertEqual([i for i, o in got.items() if o == "passed"], want, name)
        self.assertEqual(scenario_outcomes([], [Case("a", "passed", "r")]), {})

    def test_one_test_that_did_not_pass_counts_for_all(self) -> None:
        def outcome(*outcomes: str) -> str:
            return scenario_outcomes(["A-01.1"], [Case("A-01.1", o, "r") for o in outcomes])["A-01.1"]
        self.assertEqual(outcome("passed", "passed"), "passed")
        self.assertEqual(outcome("passed", "skipped"), "skipped")
        self.assertEqual(outcome("skipped", "failed", "passed"), "failed")
        self.assertEqual(outcome(), "missing")
        self.assertEqual(GAPS, ("skipped", "missing"))              # what a person may accept; never "failed"

    def test_named_checks_match_exactly(self) -> None:
        cases = [Case("exports a file", "passed", "r"), Case("exports a file (2)", "failed", "r"), Case("late", "skipped", "r")]
        self.assertEqual(check_outcomes(["exports a file", "late", "Exports a file"], cases),
                         {"exports a file": "passed", "late": "skipped", "Exports a file": "missing"})

    def test_gate_command(self) -> None:
        self.assertEqual(gate_command("`pytest -q` -> `build/r.xml`"), ("pytest -q", "build/r.xml"))
        self.assertEqual(gate_command(" ` ruff check ` "), ("ruff check", ""))
        self.assertEqual(gate_command("`a` -> ` r.xml `"), ("a", "r.xml"))
        for wrong in ("pytest", "`pytest` -> build/r.xml", "`pytest` `r.xml`", "`pytest` -> `r.xml` x", "` `", "`pytest` -> ` `"):
            self.assertIsNone(gate_command(wrong), wrong)

    def test_results_must_be_ignored_by_git(self) -> None:
        p = support.Project()
        self.addCleanup(p.cleanup)
        for f in ("app/build/r.xml", "app/seen/r.xml", "app/tracked/r.xml", ":odd/r.xml"):
            p.write(f, "<testsuite/>")
        p.sh("git add app/tracked && git commit -qm x")
        p.write(".gitignore", "build/\ntracked/\n")
        ws = Workspace(p.tmp / "specmaker")
        self.assertEqual(not_ignored(ws, p.tmp / "app", "*/r.xml"),
                         ["seen/r.xml must be ignored by Git", "tracked/r.xml must be ignored by Git"])
        self.assertEqual(not_ignored(ws, p.tmp / ":odd", "r.xml"), ["r.xml must be ignored by Git"])
        self.assertIn("outside the project", not_ignored(ws, self.tmp, "r.xml")[0])
        p.write(".git/index", "broken")
        self.assertIn("can't tell", not_ignored(ws, p.tmp / "app", "*/r.xml")[0])


if __name__ == "__main__":
    unittest.main()
