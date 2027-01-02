"""The build stays inside the approved design and plan: file boundary, conformance, accepted departures.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import SPRINT, VERIFIED, Project, commit, record, reviews, sign, start, verify_sprint

from ayuna_specmaker import documents, files
from ayuna_specmaker.checks import sprint, verifier
from ayuna_specmaker.checks.sprint import deviated_files
from ayuna_specmaker.guides import GUIDES
from ayuna_specmaker.instructions import Inputs, render
from ayuna_specmaker.model import workspace
from ayuna_specmaker.model.backlog import Backlog
from ayuna_specmaker.model.workspace import Workspace

C = "specmaker/changes/infra/"
BOUNDARY = "| Path | C/M/D | Phase | Note |\n|---|---|---|---|\n{rows}"
BACKLOG = """\
# Backlog

> **TL;DR** x

#### S1 - As an operator, I want the app deployed, so that people can use it
- **Design**: Build
- **Priority**: Must
- **Points**: 3
- **Type**: enabler
- [ ] T1.1 Write the deployment - files: {files}

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | The app runs | S1 | 3 |
"""


class PlanGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        start(p)
        p.run("new", "infra", "--track", "lite")
        p.run("set", "infra", "skip_specs", "true")

    def tearDown(self) -> None:
        self.p.cleanup()

    def design(self, rows: str = "| `deploy/app.yaml` | C | P1 | see src/other.py |") -> None:
        self.boundary(BOUNDARY.format(rows=rows))

    def to_sprint(self) -> None:
        p = self.p
        self.design()
        p.run("phase", "infra", "accredit")
        reviews(p, "infra")
        p.run("phase", "infra", "scrum")
        p.write(C + "backlog.md", BACKLOG.format(files="deploy/app.yaml"))
        p.run("phase", "infra", "sprint", "--agreed", "yes")
        commit(p)
        p.run("sprint-start", "infra", "1")

    def build(self, deviations: str = "", report: str = VERIFIED, **files: str) -> None:
        p = self.p
        p.write("deploy/app.yaml", "replicas: 3\n")
        for path, text in files.items():
            p.write(path, text)
        b = p.change("infra") / "backlog.md"
        b.write_text(b.read_text().replace("- [ ]", "- [x]"))
        p.write(C + "sprints/sprint-01.md", SPRINT.replace("## Deviations\n", f"## Deviations\n{deviations}\n"))
        commit(p, "build")
        verify_sprint(p, 1, "infra", report)

    def signed(self, *accept: str) -> dict:
        """The statement of a sprint that is signed."""
        sign(self.p, "sprint", "1", *accept, cid="infra")
        return json.loads((self.p.change("infra") / "approvals/001-sprint.json").read_text())

    def refused(self, *expect: str) -> str:
        out = self.p.run("ask", "infra", "sprint", "1", ok=False).stdout
        for text in expect:
            self.assertIn(text, out)
        return out

    def test_faithful_build_signs_off(self) -> None:
        self.to_sprint()
        self.build()
        s = self.signed()
        self.assertEqual((s["sprint"]["deviations"], s["sprint"]["departures"], s["accepted"]), ([], [], []))

    def test_code_in_a_deviation_is_no_path(self) -> None:
        c = self.p.change("infra")
        (c / "sprints").mkdir(parents=True, exist_ok=True)
        named = ["Clock.advance(**kw)", "src/gone.py", "app/(shop)/page.tsx", "my notes.py", "my *.py", "x(" + "y" * 300 + ")"]
        (c / "sprints/sprint-01.md").write_text("## Deviations\n- [x] " + " and ".join(f"`{x}`" for x in named) + " - needed\n")
        change = Workspace(self.p.tmp / "specmaker").change("infra")
        self.assertEqual(deviated_files(change, 1, Backlog()), named)                       # no list to compare with, so nothing is hidden
        code = {"app/(shop)/page.tsx": None, "my notes.py": None}              # deleted files count too
        self.assertEqual(set(deviated_files(change, 1, Backlog(), code)), {"src/gone.py", "app/(shop)/page.tsx", "my notes.py", "my *.py"})
        for bullet in ("Makefile - h", "helper.py - calls `run(x)`", "src/helper.py - uses `foo`", "**helper.py** - uses `foo`"):
            (c / "sprints/sprint-01.md").write_text(f"## Deviations\n- [x] {bullet}\n")
            f = next(x for x in ("Makefile", "src/helper.py", "helper.py") if x in bullet)
            self.assertIn(f, deviated_files(change, 1, Backlog(), {f: None}))      # a changed file, however the bullet is written

    def test_boundary_names_files_not_folders(self) -> None:
        self.design("| deploy/ | C | P1 | |")
        self.assertIn("names the folder 'deploy/'", self.p.run("check", "infra", "design", ok=False).stdout)
        self.design("| | | | |")
        self.assertIn("'### File boundary' in section 7 (Build) is empty", self.p.run("check", "infra", "record", ok=False).stdout)
        self.design("| `gen/*.pb.go` | C | P1 | generated |")
        self.p.run("check", "infra", "design")

    def test_boundary_formats(self) -> None:
        self.design("| `deploy/app.yaml`, `Makefile` | C | | see src/other.py |\n| ./a/Dockerfile | M | | |")
        change = workspace.Workspace(self.p.tmp / "specmaker").change("infra")
        self.assertEqual(documents.boundary_paths(change), ["deploy/app.yaml", "Makefile", "a/Dockerfile"])
        body = "- Makefile\n- src/a.py - replaces src/b.py\n- none\n\nAlso tests/test_a.py.\n"
        self.boundary(body)
        self.assertEqual(documents.boundary_paths(change), ["Makefile", "src/a.py"])   # prose beside a list explains it

    def boundary(self, body: str) -> list:
        record(self.p, "infra", {7: f"### Test strategy\nRender and lint.\n\n### File boundary\n{body}\n"})
        return documents.boundary_paths(workspace.Workspace(self.p.tmp / "specmaker").change("infra"))

    def test_boundary_reads_real_file_names_whole(self) -> None:
        for body, want in (("- docker-compose.override.yml (new)", ["docker-compose.override.yml"]),
                           ("- Create: values.prod.yaml", ["values.prod.yaml"]),
                           ("- .env.example (new)", [".env.example"]),
                           ("- app/(auth)/[id]/page.tsx (new)", ["app/(auth)/[id]/page.tsx"]),
                           ("- Dockerfile: base image", ["Dockerfile"]),
                           ("- src/a.py, src/b.py", ["src/a.py", "src/b.py"]),
                           ("- `src/a.py` and `src/b.py` - both", ["src/a.py", "src/b.py"]),
                           ("| Path |\n|---|\n| deploy/a.yaml (new) |\n| [x/y.md](../x/y.md) |", ["deploy/a.yaml", "x/y.md"])):
            self.assertEqual(self.boundary(body), want, body)

    def test_a_path_in_a_description_is_not_approved(self) -> None:
        for body in ("- `src/a.py`: replaces `src/old.py`", "- src/a.py - replaces src/old.py", "- `src/a.py` \u2014 replaces `src/old.py`"):
            self.assertEqual(self.boundary(body), ["src/a.py"], body)

    def test_a_folder_that_does_not_exist_yet_allows_nothing_in_it(self) -> None:
        self.assertTrue(files.path_named("charts/app/a.yaml", ["charts/app/a.yaml"]))
        self.assertFalse(files.path_named("charts/app/a.yaml", ["charts/app"]))
        self.assertFalse(files.path_named("gen/sub/a.pb.go", ["gen/*.pb.go"]))
        self.assertTrue(files.path_named("gen/sub/a.pb.go", ["gen/**/*.pb.go"]))
        self.assertTrue(files.path_named("app/[id]/page.tsx", ["app/[id]/page.tsx"]))
        for row in ("| charts/** | C | | |", "| deploy/* | C | | |", "| * | C | | |"):
            self.design(row)
            self.assertIn("names the folder", self.p.run("check", "infra", "design", ok=False).stdout)

    def test_tasks_stay_inside_the_boundary(self) -> None:
        self.design()
        for listed in ("deploy/app.yaml, deploy/extra.yaml", "deploy/", "build/compose.yml"):
            self.p.write(C + "backlog.md", BACKLOG.format(files=listed))
            out = self.p.run("check", "infra", "backlog", ok=False).stdout
            self.assertIn(f"'{listed.split(', ')[-1]}' is not in the approved File boundary", out)
        self.p.write(C + "backlog.md", BACKLOG.format(files="deploy/app.yaml"))
        self.p.run("check", "infra", "backlog")

    def test_files_in_folders_named_like_output_count(self) -> None:
        self.to_sprint()
        self.build(**{"build/compose.yml": "services: {cache: {}}\n"})
        self.refused("build/compose.yml changed but is outside", ".gitignore")

    def test_uncommitted_files_in_folders_named_like_output_count(self) -> None:
        self.to_sprint()
        self.build()
        self.p.write("dist/extra.yaml", "x: 1\n")
        self.p.write("node_modules/x/index.js", "1\n")
        self.p.write(".git/info/exclude", "node_modules/\n")
        self.refused("the code changed since the gates ran")
        verify_sprint(self.p, 1, "infra")
        self.assertNotIn("node_modules", self.refused("not committed: dist/extra.yaml"))
        self.p.sh("git add dist && git commit -qm x")
        self.assertNotIn("node_modules", self.refused("dist/extra.yaml changed but is outside"))

    def test_major_findings_need_a_person(self) -> None:
        self.to_sprint()
        self.build(report=VERIFIED.replace("| match |", "| differs |").replace(
            "None above a Nit.", "### G1 [Major] Five replicas, design says three").replace("PASS", "PASS-WITH-NOTES"))
        self.refused("G1 Five replicas, design says three", '--accept finding:G1 "<reason>"')
        self.assertIn("G9", self.p.run("ask", "infra", "sprint", "1", "--accept", "finding:G1", "x", "--accept", "finding:G9", "x", ok=False).stdout)
        accept = ("--accept", "finding:G1", "agreed with ops")
        self.assertIn("G1 Five replicas", self.p.run("ask", "infra", "sprint", "1", *accept).stdout)
        self.assertEqual(self.signed(*accept)["accepted"], [{"type": "finding", "name": "G1", "reason": "agreed with ops"}])

    def test_deviations_are_shown_and_recorded(self) -> None:
        self.to_sprint()
        self.build("- [x] `ops/extra.yaml` - asked by ops (L-004)", **{"ops/extra.yaml": "x: 1\n"})
        self.assertIn("deviation from the plan: `ops/extra.yaml` - asked by ops", self.p.run("ask", "infra", "sprint", "1").stdout)
        s = self.signed()
        self.assertEqual(len(s["sprint"]["deviations"]), 1)
        self.assertEqual(sorted(s["code"]), ["deploy/app.yaml", "ops/extra.yaml"])

    def test_wrapped_deviations_are_shown_whole_and_other_text_is_refused(self) -> None:
        self.to_sprint()
        self.build("- [x] `ops/extra.yaml` - asked by ops, and\n  now a public ingress", **{"ops/extra.yaml": "x: 1\n"})
        f = self.p.tmp / C / "sprints/sprint-01.md"
        good = f.read_text()
        for other in ("We also added redis.", "1. [x] redis", "| redis | why |"):
            f.write_text(good.replace("## Deviations\n", f"## Deviations\n{other}\n\n"))
            self.refused("text outside a bullet")
        f.write_text(good)
        self.assertIn("and now a public ingress", self.p.run("ask", "infra", "sprint", "1").stdout)

    def test_findings_in_another_form_are_refused(self) -> None:
        for head in ("### G1: [Major] x", "### G1 - [Major] x", "#### G1 [Major] x", "### G1 [**Blocker**] x",
                     "### 1. [Major] x", "- **G1** [Major] x"):
            errs = verifier.check_conformance(VERIFIED.replace("None above a Nit.", head), "v", "PASS").errors
            self.assertIn("cannot read the finding", "\n".join(errs), head)

    def test_conformance_table(self) -> None:
        def errors(text: str, verdict: str = "PASS") -> str:
            return "\n".join(verifier.check_conformance(text, "v", verdict).errors)
        self.assertEqual(errors(VERIFIED), "")
        self.assertIn("no '## Design conformance' table", errors("Verdict: PASS\n"))
        self.assertIn("no '## Design conformance' table", errors(VERIFIED.replace("| as designed | record#7 | code:src | match |\n", "")))
        self.assertIn("no Blocker or Major", errors(VERIFIED.replace("| match |", "| extra |")))
        self.assertIn("must be match, differs", errors(VERIFIED.replace("| match |", "| mostly |")))
        two = VERIFIED.replace("## Findings", "| Extra | Source | Built at | Result |\n|---|---|---|---|\n"
                               "| b | - | code:x | match |\n\n## Findings")
        self.assertEqual(errors(two), "")
        blocker = VERIFIED.replace("| match |", "| extra |").replace("None above a Nit.", "### G1 [Blocker] Ingress added")
        self.assertIn("a report with a Blocker is FAIL", errors(blocker))
        self.assertEqual(errors(blocker, "FAIL"), "")

    def test_boundary_entries_with_labels_notes_and_other_columns(self) -> None:
        def read(body: str) -> "tuple[list[str], list[str]]":
            self.boundary(body)
            return documents.read_boundary(workspace.Workspace(self.p.tmp / "specmaker").change("infra"))
        two = ["src/a.py", "src/b.py"]
        for body in ("- `src/a.py` (C), `src/b.py` (M)", "- Rename: `src/a.py` -> `src/b.py`",
                     "- **Create**: `src/a.py`\n- Test: `src/b.py`", "1. src/a.py\n2. src/b.py", "+ src/a.py\n+ src/b.py",
                     "- Backend:\n  - src/a.py\n  - src/b.py", "```\nsrc/a.py\nsrc/b.py\n```",
                     "| C/M/D | Path |\n|---|---|\n| C | src/a.py |\n| M | src/b.py |",
                     "| # | File |\n|---|---|\n| 1 | src/a.py and src/b.py |",
                     "- `src/a.py`, `src/b.py` - take over from\n  `src/old.py` without editing it",
                     "- src/a.py\n- src/b.py\n\nNot touched: `src/billing.py`. Nothing else under `src/` changes."):
            self.assertEqual(read(body), (two, []), body)
        for bad in ("- Makefile asked by ops", "- `src/a.py`\n- Not touched: `src/b.py`", "#### Not touched\n- `src/b.py`",
                    "- `src/a.py`\n- Out of scope: src/b.py", "- `src/b.py` is not touched", "- `src/b.py` - unchanged",
                    "- `src/a.py`\n  - `src/b.py` is not edited", "- Not touched:\n  - `src/b.py`",
                    "| Path | Note |\n|---|---|\n| src/b.py | not changed |", "Not touched:\n- src/b.py",
                    "Modify `src/a.py`. Do not touch `src/b.py`.", "- `src/a.py` and its test `src/b.py`", "- See `src/b.py`", "**Unchanged**\n- `src/b.py`",
                    "- `src/b.py` - reused, not modified", "| Path | C/M/D |\n|---|---|\n| `src/b.py` | - |",
                    "These files are not touched:\n- `src/b.py`", "- Based on: `src/b.py`", "- src/a.py replaces src/b.py", "- Build: Makefile"):
            self.assertTrue(read(bad)[1], bad)
        for body in ("- `src/a.py`; `src/b.py`", "- `src/a.py` / `src/b.py`", "- `src/a.py` + `src/b.py`", "- `src/a.py` `src/b.py`",
                     "- src/a.py; src/b.py", "- `src/a.py` - new, not exported\n  - Test: `src/b.py`\n  - replaces the old one",
                     "| File group | Path |\n|---|---|\n| core | `src/a.py` `src/b.py` |",
                     "| Path |\n|---|\n| src/a.py |\n\n| src/b.py |", "`src/a.py` and `src/b.py`."):
            self.assertEqual(read(body), (two, []), body)
        row = "| Path | C/M/D | Phase | Note |\n|---|---|---|---|\n| `src/a.py` | M | P1 | {} |\n| `src/b.py` | C | P1 | |"
        for note in ("never logs the token", "no change to the public interface; adds the limit", "unchanged public API; new limit",
                     "not part of the public API", "read-only", "do not log tokens here", "must never block the request"):
            self.assertEqual(read(row.format(note)), (two, []), note)
            self.assertEqual(read(f"- `src/a.py` - {note}\n- `src/b.py`"), (two, []), note)
        for intro in ("This change touches these files and no others:", "No other file changes. The files are:", "**Phase 1**",
                      "Exact files (globs only for generated output, no folders):", "#### Phase 1 (no migration)"):
            self.assertEqual(read(intro + "\n\n- src/a.py\n- src/b.py"), (two, []), intro)
        self.assertEqual(read("- `src/a.py` - the new module\n  - uses `src/util.py`\n  - adds `foo()`\n- `src/b.py`"), (two, []))
        read("- Makefile asked by ops")
        self.assertIn("cannot read the File boundary entry", self.p.run("check", "infra", "design", ok=False).stdout)

    def test_deviations_cannot_hide(self) -> None:
        def read(body: str) -> "tuple[list[str], list[str], bool]":
            self.p.write(C + "sprints/sprint-01.md", "## Deviations\n" + body + "\n\n## Verification\nx\n")
            return sprint.parse_deviations(workspace.Workspace(self.p.tmp / "specmaker").change("infra"), 1)
        for none in ("", "None", "- None.", "_None_", "No deviations.", "- n/a", "-"):
            self.assertEqual(read(none), ([], [], False), none)
        for hidden in ("None of the checks were built", "N/A for storage; replicas is 5", "none: also added redis"):
            self.assertEqual(read("- [x] " + hidden)[0], [hidden])
        self.assertEqual(read("- a\n\n## Deviations (after reopening)\n- [ ] b"), (["a", "b"], [], True))
        self.assertEqual(read("- a\n```\n# x\n```\n- b")[0], ["a ``` # x ```", "b"])

    def test_declared_files_need_no_backticks(self) -> None:
        self.to_sprint()
        self.build(deviations="- [x] Makefile - not part of the plan; ops asked\n- [x] ./ops/extra.yaml - asked\n- [x] .env.example - asked\n", **{"Makefile": "x:\n", "ops/extra.yaml": "x: 1\n", ".env.example": "A=\n"})
        self.signed()

    def test_a_title_that_says_deviation_is_not_the_section(self) -> None:
        self.to_sprint()
        self.build()
        f = self.p.tmp / C / "sprints/sprint-01.md"
        f.write_text("# Sprint 1: price-deviation-alerts\n" + f.read_text().split("\n", 1)[1])
        self.signed()

    def test_a_rename_does_not_hide_the_file_that_went_away(self) -> None:
        self.p.write("src/legacy.py", "".join(f"line_{i} = {i}\n" for i in range(40)))
        self.p.sh("git add -A && git commit -qm x && git branch -f main")
        self.to_sprint()
        self.build()
        self.p.sh("git mv -f src/legacy.py deploy/app.yaml && git commit -qm move")
        self.refused("src/legacy.py changed but is outside")

    def test_finding_forms(self) -> None:
        def odd(findings: str) -> "list[str]":
            return verifier.read_findings(VERIFIED.replace("None above a Nit.", findings))[1]
        for bad in ("### G1 (Major) x", "### G2 Major: x", "### Major: x", "1. G1 [Major] x"):
            self.assertEqual(odd(bad), [bad])
        for good in ("### G1 [Major] a\n```\n### x\n```\n\n### G2 [Major] b", "### G1 [Major] a\n\n---\n\n### G2 [Nit] b",
                     "### G1 [Nit] was [Major] in r1", "### G2 [Nit] x\n- G1 [Major] of round 1 is fixed"):
            self.assertEqual(odd(good), [], good)
        for bad in ("- **G2 [Major]** x", "- **Major**: x", "- Major: x", "**Major** x", "G1 (Major): x", "| G1 | Major | x |",
                    "```\n### G2 [Major] x\n```"):
            self.assertTrue(odd("### G1 [Nit] a\n\n" + bad), bad)
        for good in ("- Major: none", "Blocker: 0, Major: 0", "No Major findings.", "### G1 [Nit] x\n- Major version differs", "Major findings: 1",
                     "### G1 [Nit] x\n- it is not\n  Major, since declared\n  major-version pin"):
            self.assertEqual(odd(good), [], good)
        listed = "### G1 [Nit] a\n- ```yaml\n  a: 1\n  ```\n### G2 [Major] `<!--` b\n\n### G3 [Major] c"
        self.assertEqual(len(verifier.verifier_findings(VERIFIED.replace("None above a Nit.", listed), "major")), 2)
        self.assertIn("never closed", "\n".join(verifier.check_conformance(VERIFIED + "\n```\nx\n", "v", "PASS").errors))
        gap = VERIFIED.replace("| match |\n", "| match |\n\n| 3 replicas | s | c | differs |\n")
        self.assertIn("differs", verifier.conformance_results(gap))

    def test_every_reviewer_is_told_to_report_defects_only(self) -> None:
        """One shared rule reaches every design reviewer and the verifier; no persona asks for ideas."""
        for who in sorted(f.stem for f in (GUIDES / "reviewers").glob("*.md")):
            if who in ("rules", "verifier-report") or who.endswith("-spike"):
                continue            # parts of an instruction file, no reviewer
            text = render(Inputs(change="x", who=who, mode="REVIEW", track="full", spike=False, round=1, report="r.md", files=["a.md"]))
            self.assertIn("**Report defects only**", text, who)


if __name__ == "__main__":
    unittest.main()
