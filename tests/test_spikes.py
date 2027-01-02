"""The roadmap as something signed, and spikes: changes whose only product is an answer (design 4.1, 4.4, 4.5).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import EXPERIMENT, WHY, answered, challenge, milestone, plan, planned, roadmap, row, set_row, spike
from support import (
    BACKLOG,
    LITE,
    NO_TOPICS,
    RETRO,
    approved,
    commit,
    design,
    docs_to_retro,
    on_page,
    ready,
    record,
    report,
    requirement,
    reviews,
    sign,
    start,
    verify_sprint,
    write_area,
)

CID = "session-expiry"
TWO = roadmap(milestone("m1-login", row(CID), row("roles", needs=CID)), milestone("m2-more", row("import", sprints=3)))


class Case(unittest.TestCase):
    from_here = staticmethod(start)

    def setUp(self) -> None:
        self.p = ready(self.from_here)
        self.addCleanup(self.p.cleanup)

    def out(self, *args: str, ok: bool | None = None) -> str:
        r = self.p.run(*args, ok=ok)
        return r.stdout + r.stderr

    def text(self, cid: str, n: str) -> dict:
        folder = next(x for x in [self.p.tmp / f"specmaker/changes/{cid}", *(self.p.tmp / "specmaker/archive").glob(f"*-{cid}")] if x.is_dir())
        return json.loads(next(folder.glob(f"approvals/{n}-*.json")).read_text())


class Signed(Case):
    def test_a_person_signs_the_roadmap(self) -> None:
        """Acceptance A2."""
        p = self.p
        self.assertIn("phase=ideate", self.out("new", "the-plan", "--kind", "roadmap", ok=True))
        plan(p, TWO)
        record(p, "the-plan", base={**WHY, 3: challenge(CID, "roles")})
        self.assertIn("no row for the feature(s) import", self.out("ask", "the-plan", "design", ok=False))
        record(p, "the-plan", base={**WHY, 3: challenge(CID, "roles", "import")})
        self.assertIn("accredit-r1-challenger.md", p.run("check", "the-plan", "design", "--prepare-review").stdout)
        self.assertIn("missing", self.out("ask", "the-plan", "design", ok=False))
        reviews(p, "the-plan")
        out = self.out("ask", "the-plan", "design", ok=True)
        for says in ("roadmap: import [m2-more] Gives import; Must, needs nothing, risk Low, 3 sprint(s)", f"roadmap in order: {CID}, roles, import",
                     "roadmap in total: 5 sprint(s), before: 0", "milestone m1-login: it works"):
            self.assertIn(says, out)
        self.assertIn("nobody signed", self.out("new", "import", ok=False))
        sign(p, "design", cid="the-plan", reject="too much")
        self.assertEqual(p.state("the-plan")["phase"], "ideate")
        sign(p, "design", cid="the-plan")
        s = self.text("the-plan", "002")
        self.assertEqual((s["roadmap"]["total"], s["roadmap"]["order"], s["roadmap"]["rows"]["import"]["sprints"]), (5, [CID, "roles", "import"], 3))
        p.run("archive", "the-plan")
        commit(p)
        p.run("audit", "--allow-unsigned")
        self.assertIn("appetite: at most 3 sprint(s) (from its row of the roadmap)", self.out("new", "import", ok=True))
        # an edit that nobody signed
        set_row(p, "roles", row("roles", needs=CID, sprints=2))
        self.assertIn("differs from the one that was signed", self.out("new", "roles", ok=False))

    def test_what_was_kept_is_copied(self) -> None:
        p = self.p
        p.run("new", "the-plan", "--kind", "roadmap")
        plan(p, TWO)
        record(p, "the-plan", base={**WHY, 3: challenge(CID, "roles", "import")})
        n = reviews(p, "the-plan")
        v = json.loads((p.change("the-plan") / f"reviews/design-r{n}.json").read_text())
        p.write(f"specmaker/changes/the-plan/reviews/accredit-r{n}-challenger.md",
                report(v["fingerprint"], (), findings="### G1 [Major] Roles may wait\n- Evidence: doc:record#3\n- Breaks: G1"))
        self.assertIn("is open", self.out("ask", "the-plan", "design", ok=False))
        p.run("ledger", "the-plan", "--kind", "kept", "--ref", f"accredit-r{n}-challenger#G1", "the auditors want roles")
        sign(p, "design", cid="the-plan")
        self.assertIn("copied 1 decision(s)", self.out("new", CID, ok=True))
        self.assertIn("the auditors want roles", (p.change() / "ledger.md").read_text())

    def test_a_change_signs_its_own_row_only(self) -> None:
        p = self.p
        planned(p, "the-plan", TWO)
        p.run("new", CID)
        design(p)
        set_row(p, CID, row(CID, sprints=2))
        set_row(p, "import", row("import", sprints=9))
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG)
        self.assertIn("'import' was changed, and no signature covers that. A change of kind `roadmap` signs that", self.out("ask", CID, "design", ok=False))
        set_row(p, "import", row("import", sprints=3))
        self.assertIn("sprints 1 -> 2", self.out("ask", CID, "design", ok=True))
        sign(p, "design")
        self.assertEqual(list(self.text(CID, "001")["roadmap"]["rows"]), [CID])
        p.run("phase", CID, "sprint")
        # after that the row is part of what was approved
        set_row(p, CID, row(CID, sprints=3))
        self.assertIn(f"the row of '{CID}' changed after it was approved", self.out("sprint-start", CID, "1", ok=False))
        sign(p, "design")
        self.assertEqual(p.state()["approval"]["row"]["sprints"], 3)
        p.run("sprint-start", CID, "1")

    def test_a_started_feature_keeps_its_row(self) -> None:
        p = self.p
        planned(p, "the-plan", TWO)
        p.run("new", CID)
        p.run("new", "more", "--kind", "roadmap")
        set_row(p, CID, row(CID, sprints=5))
        record(p, "more", base={**WHY, 3: challenge(CID)})
        reviews(p, "more")
        self.assertIn(f"'{CID}' has started ('{CID}'), so its row changes only with its own signature", self.out("ask", "more", "design", ok=False))

    def test_a_feature_waits_until_what_it_needs_is_on_main(self) -> None:
        """Acceptance A21."""
        p = self.p
        write_area(p, "base", "BASE")
        planned(p, "the-plan", roadmap(milestone("m1", row("words"), row("next", needs="words"))))
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        p.run("new", "next", "--track", "lite", "--kind", "docs")
        record(p, "next", {8: NO_TOPICS + on_page("b", requirement("B-01"), new=True)})
        p.run("phase", "next", "accredit")
        reviews(p, "next")
        self.assertIn("'words' was never started", self.out("ask", "next", "design", ok=False))
        docs_to_retro(p, "words", NO_TOPICS + on_page("a", requirement("A-01"), new=True))
        # a design may rely on one that is signed and not built yet; it is finished only after it
        record(p, "next", {8: NO_TOPICS + on_page("b", requirement("B-01"), new=True)})
        reviews(p, "next")
        sign(p, "design", cid="next")
        p.run("phase", "next", "retro")
        p.write("specmaker/changes/next/retro.md", RETRO)
        commit(p)
        self.assertIn("'words' isn't archived yet", self.out("archive", "next", ok=False))
        p.run("archive", "words")
        commit(p)
        self.assertIn("'words' is archived here, and not on main yet", self.out("archive", "next", ok=False))
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        self.out("archive", "next", ok=True)

    def test_the_master_changed_since_the_approval(self) -> None:
        p = self.p
        docs_to_retro(p, "first", NO_TOPICS + on_page("identity/session", requirement("AUTH-01"), new=True))
        p.run("archive", "first")
        commit(p)
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        p.run("new", CID, "--track", "lite", "--kind", "code")
        body = {**LITE, 2: "AUTH-01 in `src/` and `tests/`.\n\n### Must keep working\n- none: new\n",
                8: NO_TOPICS + on_page("identity/session", requirement("AUTH-01", change="modified").replace("[AUTH-01.1]", "[AUTH-01.1]"))}
        record(p, base=body)
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG.replace("AUTH-01.1, AUTH-01.2", "AUTH-01.1").replace("Build, D1", "Build"))
        commit(p)
        p.run("phase", CID, "sprint", "--agreed", "yes")
        commit(p)
        page = p.tmp / "docs/design/app/identity/session.md"
        page.write_text(page.read_text().replace("SHALL end idle", "SHALL always end idle"))
        commit(p)
        self.assertIn("changed since the design was approved", self.out("sprint-start", CID, "1", ok=False))


class Kinds(Case):
    def test_a_draft_becomes_a_roadmap(self) -> None:
        p = self.p
        p.run("new", CID)
        design(p)
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG)
        out = self.out("set", CID, "kind", "roadmap", ok=True)
        self.assertIn("aside.md", out)
        self.assertEqual((p.state()["kind"], p.state()["phase"], p.state()["track"]), ("roadmap", "ideate", "full"))
        text = p.record().read_text()
        self.assertIn("A stolen cookie works forever", text)
        self.assertNotIn("## 8.", text)
        self.assertIn("### Requirement: [AUTH-01]", (p.change() / "aside.md").read_text())
        self.assertFalse((p.change() / "backlog.md").exists())
        self.assertNotIn("has no section", self.out("check", CID, "record"))
        self.assertIn("kind must be code, design, build, docs, roadmap, spike", self.out("set", CID, "kind", "epic", ok=False))
        self.assertIn("it is roadmap already", self.out("set", CID, "kind", "roadmap", ok=False))

    def test_a_kind_stands_once_something_is_approved(self) -> None:
        self.p.run("new", CID)
        approved(self.p)
        self.assertIn("`amend` first", self.out("set", CID, "kind", "spike", ok=False))

    def test_the_track_of_a_kind(self) -> None:
        self.assertIn("a spike is always on the lite track", self.out("new", "x", "--kind", "spike", "--track", "full", ok=False))
        self.assertIn("a roadmap is always on the full track", self.out("new", "x", "--kind", "roadmap", "--track", "lite", ok=False))


class Spikes(Case):
    def test_an_answer_settles_what_follows(self) -> None:
        """Acceptance A10."""
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row("spike-parser", gives="Spike: streaming", risk="High"),
                                                row("import", needs="spike-parser", sprints=4), row("roles"))))
        spike(p)
        self.assertEqual((p.state("spike-parser")["track"], p.state("spike-parser")["kind"]), ("lite", "spike"))
        self.assertEqual([x.name for x in p.change("spike-parser").glob("reviews/accredit-*")], ["accredit-r1-readiness.md"])
        answered(p, said="loads")
        commit(p, "answer")
        verify_sprint(p, cid="spike-parser")
        self.assertIn("changes 'import', and its row is still as it was signed", self.out("ask", "spike-parser", "sprint", "1", ok=False))
        set_row(p, "import", row("import", needs="spike-parser", sprints=6))
        set_row(p, "roles", row("roles", sprints=2))
        self.assertIn("the result 'loads' doesn't change roles", self.out("ask", "spike-parser", "sprint", "1", ok=False))
        set_row(p, "roles", row("roles"))
        commit(p, "rows")
        self.assertIn("reviews/", self.out("ask", "spike-parser", "sprint", "1", ok=False))        # the rows get a review
        reviews(p, "spike-parser")
        verify_sprint(p, cid="spike-parser")
        out = self.out("ask", "spike-parser", "sprint", "1", ok=True)
        for says in ("the answer: loads", "Measured 40 MB at 2 GB", "sprints 4 -> 6"):
            self.assertIn(says, out)
        sign(p, "sprint", "1", cid="spike-parser")
        s = self.text("spike-parser", "001")
        self.assertEqual(s["roadmap"]["rows"]["import"]["sprints"], 6)
        self.assertTrue(any(f.endswith("experiment/try.py") for f in s["files"]), s["files"])
        p.run("phase", "spike-parser", "retro")
        p.write("specmaker/changes/spike-parser/retro.md", RETRO)
        commit(p)
        p.run("archive", "spike-parser")
        commit(p, "archived")
        p.run("audit", "--allow-unsigned")
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        self.assertIn("result of the spike spike-parser: loads", self.needs_it())

    def needs_it(self, unknowns: str = "None: the spike settled it.\n", ok: bool | None = True) -> str:
        p = self.p
        if not p.change("import").exists():
            p.run("new", "import", "--track", "lite", "--kind", "docs")
        p.edit(lambda st: st.update(phase="propose"), "import") if p.state("import")["phase"] != "propose" else None
        record(p, "import", {4: unknowns, 8: NO_TOPICS + on_page("b", requirement("B-01"), new=True)})
        p.run("phase", "import", "accredit")
        reviews(p, "import")
        return self.out("ask", "import", "design", ok=ok)

    def test_an_unclear_answer_leaves_no_silent_guess(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row("spike-parser", gives="Spike: streaming"), row("import", needs="spike-parser"))))
        spike(p)
        answered(p, said="unclear")
        commit(p, "answer")
        verify_sprint(p, cid="spike-parser")
        self.assertIn("'import' needs this spike, and its answer is unclear", self.out("ask", "spike-parser", "sprint", "1", ok=False))
        set_row(p, "import", row("import", needs="spike-parser").replace("Uses its result", "Assumes that it streams; tripwire: memory over 1 GB in the load test"))
        commit(p, "rows")
        reviews(p, "spike-parser")
        verify_sprint(p, cid="spike-parser")
        sign(p, "sprint", "1", cid="spike-parser")
        p.run("phase", "spike-parser", "retro")
        p.write("specmaker/changes/spike-parser/retro.md", RETRO)
        commit(p)
        p.run("archive", "spike-parser")
        commit(p, "archived")
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        self.assertIn("the spike 'spike-parser' ended unclear", self.needs_it(ok=False))
        p.run("ledger", "import", "--kind", "fix", "--ref", "U1", "assume it for now")
        self.needs_it("| ID | Unknown | Affects | Class | Answer |\n|---|---|---|---|---|\n"
                      "| U1 | Does it stream (spike-parser)? | B-01 | assume | Yes; tripwire: memory over 1 GB |\n")

    def test_the_experiment_is_agreed_first(self) -> None:
        p = self.p
        for bad, says in ((EXPERIMENT.replace("- Hours: 2\n", ""), "- Hours: <number>"), (EXPERIMENT.replace("- Money: 0\n", ""), "- Money: ..."),
                          (EXPERIMENT.replace("| loads | It needs memory | import |\n", ""), "at least two possible"),
                          (EXPERIMENT.replace("| none |", "| |"), "doesn't say which features")):
            with self.subTest(says):
                self.setUp()
                p = self.p
                with self.assertRaises(AssertionError) as e:
                    spike(p, experiment=bad)
                self.assertIn(says, str(e.exception))

    def test_a_spike_changes_no_product_code_and_has_a_limit(self) -> None:
        p = self.p
        spike(p)
        self.assertIn("m1-answers", (p.tmp / "docs/design/roadmap.md").read_text())         # its row came with it
        answered(p)
        p.write("src/x.py", "x = 1\n")
        commit(p)
        verify_sprint(p, cid="spike-parser")
        self.assertIn("a spike changes no product code and no page of the design: revert src/x.py", self.out("ask", "spike-parser", "sprint", "1", ok=False))
        p.sh("git rm -q src/x.py && git commit -qm back")
        verify_sprint(p, cid="spike-parser")
        told = max((p.change("spike-parser") / "reviews/instructions").glob("sprint-01-*.md"), key=lambda x: x.stat().st_mtime_ns)
        self.assertIn("- docs/design/roadmap.md\n", told.read_text())
        f = p.record("spike-parser")
        good = f.read_text()
        f.write_text(good.replace("Result: streams", "Result: maybe"))
        self.assertIn("the result 'maybe' is none of those listed", self.out("ask", "spike-parser", "sprint", "1", ok=False))
        f.write_text(good.replace("2 GB", "3 GB", 1) if "made-up file of 2 GB" in good else good)
        self.assertIn("changed", self.out("ask", "spike-parser", "sprint", "1", ok=False))        # the experiment is locked
        f.write_text(good)
        sign(p, "sprint", "1", cid="spike-parser")
        f.write_text(good.replace("Measured 40 MB", "Measured 4 MB"))
        self.assertIn("changed", self.out("audit", "--allow-unsigned", ok=False))                 # and so is the signed answer

    def test_a_dropped_change_leaves_the_roadmap_right(self) -> None:
        p = self.p
        spike(p)
        commit(p)
        p.edit(lambda st: None, "spike-parser")
        sign(p, "drop", "--reason", "no longer needed", cid="spike-parser")
        commit(p)
        self.assertRegex(self.out("roadmap"), r"spike-parser\s+dropped")
        p.run("audit", "--allow-unsigned")

    def test_the_backlog_is_fixed(self) -> None:
        p = self.p
        spike(p)
        b = p.change("spike-parser") / "backlog.md"
        b.write_text(b.read_text().replace("Run the experiment", "Build the import"))
        self.assertIn("backlog.md", self.out("check", "spike-parser", "backlog", ok=False))


class Doctor(Case):
    def test_it_names_a_missing_security_gate(self) -> None:
        pm = self.p.tmp / "specmaker/project.md"
        self.assertNotIn("security", self.out("doctor"))
        pm.write_text("\n".join(x for x in pm.read_text().splitlines() if not x.startswith("- security:")) + "\n")
        self.assertRegex(self.out("doctor"), r"WARN.*security")



if __name__ == "__main__":
    unittest.main()
