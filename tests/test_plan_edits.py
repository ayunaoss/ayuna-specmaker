"""How the roadmap, the kinds and the answers of spikes hold when plans change (design 4.1, 4.4, 4.5).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import EXPERIMENT, WHY, answered, challenge, milestone, planned, roadmap, row, set_row, spike
from support import (
    BACKLOG,
    NO_TOPICS,
    RETRO,
    Project,
    approved,
    commit,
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
SPIKED = roadmap(milestone("m1", row("spike-parser", gives="Spike: streaming"), row("import", needs="spike-parser", sprints=4), row("roles")))


def merge(p: Project) -> None:
    p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")


class Case(unittest.TestCase):
    from_here = staticmethod(start)

    def setUp(self) -> None:
        self.p = ready(self.from_here)
        self.addCleanup(self.p.cleanup)

    def out(self, *args: str, ok: bool | None = None) -> str:
        r = self.p.run(*args, ok=ok)
        return r.stdout + r.stderr

    def ask_spike(self, ok: bool | None = None) -> str:
        return self.out("ask", "spike-parser", "sprint", "1", ok=ok)

    def finish_spike(self) -> None:
        p = self.p
        sign(p, "sprint", "1", cid="spike-parser")
        p.run("phase", "spike-parser", "retro")
        p.write("specmaker/changes/spike-parser/retro.md", RETRO)
        commit(p)

    def dropped(self, cid: str, kind: str = "docs") -> str:
        p = self.p
        p.run("new", cid, "--track", "lite", "--kind", kind)
        record(p, cid, {8: NO_TOPICS + on_page("a", requirement("A-01"), new=True)})
        p.run("phase", cid, "accredit")
        reviews(p, cid)
        sign(p, "design", cid=cid)
        p.run("ask", cid, "drop", "--reason", "not now")
        commit(p, "work")
        said = p.run("sign", cid, "--approve", "--by", "Ravi").stdout
        commit(p, "dropped")
        return said


class Roadmaps(Case):
    def test_the_audit_holds_when_the_row_of_an_ended_change_goes_on(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row("base"), row("next", needs="base"))))
        said = self.dropped("base")
        self.assertIn("docs/design docs/index.md", said)                    # the commit has the row too
        planned(p, "less", roadmap(milestone("m1", row("next"))))
        p.run("audit", "--allow-unsigned")

    def test_a_started_again_feature_changes_its_row(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row("base"), row("next", needs="base"))))
        self.dropped("base")
        self.assertIn("kind=docs", self.out("new", "base", "--again", "--track", "lite", ok=True))
        set_row(p, "base", row("base", sprints=2))
        record(p, "base-2", {8: NO_TOPICS + on_page("a", requirement("A-01"), new=True)})
        p.run("phase", "base-2", "accredit")
        reviews(p, "base-2")
        sign(p, "design", cid="base-2")
        p.run("audit", "--allow-unsigned")

    def test_a_roadmap_change_is_no_feature_of_its_own(self) -> None:
        p = self.p
        p.run("new", "export", "--kind", "roadmap")
        p.write("docs/design/roadmap.md", roadmap(milestone("m1", row("export"), row("export-mail", needs="export"))))
        record(p, "export", base={**WHY, 3: challenge("export", "export-mail")})
        reviews(p, "export")
        self.assertIn("'export' is this change, and also a feature in the table", self.out("ask", "export", "design", ok=False))

    def test_amend_leads_back_to_ideate(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED, archive=False)
        p.run("cr", "add", "the-plan", "--title", "one more feature", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "yes", cid="the-plan")
        p.run("amend", "the-plan", "--reason", "one more feature", "--cr", "CR-001")
        self.assertEqual(p.state("the-plan")["phase"], "ideate")

    def test_an_edit_after_the_signature_is_named(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED, archive=False)
        set_row(p, "roles", row("roles", sprints=9))
        commit(p)
        for cmd in (("archive", "the-plan"), ("audit", "--allow-unsigned")):
            self.assertIn("changed after 'the-plan' was signed (roles)", self.out(*cmd, ok=False))
        set_row(p, "roles", row("roles"))
        p.run("archive", "the-plan")

    def test_status_names_an_edit_after_the_signature(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED, archive=False)
        set_row(p, "roles", row("roles", sprints=9))
        commit(p)
        self.assertRegex(self.out("status", "the-plan"), r"next: .*changed after 'the-plan' was signed \(roles\)")

    def test_the_later_of_two_quick_signatures_counts(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED)
        planned(p, "plan2", SPIKED.replace(row("roles"), row("roles", sprints=2)))
        self.out("new", "roles", ok=True)
        said = [json.loads(f.read_text())["at"] for f in (p.tmp / "specmaker/archive").glob("*/approvals/001-*.json")]
        self.assertEqual(len(set(said)), 2)

    def test_the_drafts_of_others_block_nothing_that_is_signed(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED, archive=False)
        p.run("new", "extra")
        f = p.tmp / "docs/design/roadmap.md"
        f.write_text(f.read_text() + milestone("m2", row("extra")))
        commit(p)
        p.run("audit", "--allow-unsigned")
        p.run("new", "plan2", "--kind", "roadmap")
        set_row(p, "roles", row("roles", sprints=2))
        commit(p)
        p.run("archive", "the-plan")

    def test_a_drop_says_what_stays(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED, archive=False)
        self.assertIn("rows of the roadmap that stay signed: spike-parser, import, roles", self.out("ask", "the-plan", "drop", "--reason", "dead", ok=True))

    def test_edits_that_nobody_signed_are_named_when_their_change_ends(self) -> None:
        p = self.p
        for end in (("set", "plan-a", "kind", "code"), ("archive", "plan-b", "--dropped", "no")):
            cid = end[1]
            p.run("new", cid, "--kind", "roadmap")
            p.write("docs/design/roadmap.md", SPIKED)
            commit(p)
            self.assertIn("edits that nobody signed: spike-parser (new), import (new), roles (new)", self.out(*end, ok=True))

    def test_the_challenge_of_a_roadmap_can_be_accepted_as_weaker(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED)
        p.run("new", "less", "--kind", "roadmap")
        record(p, "less", base={**WHY, 3: challenge("import")})
        set_row(p, "import", row("import", needs="spike-parser", sprints=5))
        reviews(p, "less", mark="weaker")
        out = self.out("ask", "less", "design", ok=False)
        names = re.findall(r'--accept "(weaker:[^"]+)"', out)
        self.assertTrue([x for x in names if "roadmap" in x], out)
        self.out("ask", "less", "design", *(y for x in names for y in ("--accept", x, "fine")), ok=True)

    def test_what_was_kept_survives_a_later_signature(self) -> None:
        p = self.p
        p.run("new", "the-plan", "--kind", "roadmap")
        p.write("docs/design/roadmap.md", SPIKED)
        record(p, "the-plan", base={**WHY, 3: challenge("spike-parser", "import", "roles")})
        n = reviews(p, "the-plan")
        v = json.loads((p.change("the-plan") / f"reviews/design-r{n}.json").read_text())
        p.write(f"specmaker/changes/the-plan/reviews/accredit-r{n}-challenger.md",
                report(v["fingerprint"], (), findings="### G1 [Major] Import may wait\n- Evidence: doc:record#3\n- Breaks: G1"))
        p.run("ledger", "the-plan", "--kind", "kept", "--ref", f"accredit-r{n}-challenger#G1", "the auditors want it")
        sign(p, "design", cid="the-plan")
        p.run("archive", "the-plan")
        commit(p)
        spike(p)
        answered(p, said="loads")
        set_row(p, "import", row("import", needs="spike-parser", sprints=6))
        commit(p, "answer")
        reviews(p, "spike-parser")
        verify_sprint(p, cid="spike-parser")
        self.finish_spike()
        self.assertIn("copied 1 decision(s)", self.out("new", "import", ok=True))


class Kinds(Case):
    def test_a_full_code_change_begins_with_the_challenger(self) -> None:
        p = self.p
        p.run("new", CID, "--kind", "docs")
        record(p, sections={6: "", 7: "", 8: ""})
        for steps in ((("kind", "code"),), (("track", "lite"), ("kind", "code"), ("track", "full"))):
            with self.subTest(steps):
                p.edit(lambda st: st.update(kind="docs", track="full", phase="propose", ideate_done=True, ideate_first=False))
                for key, value in steps:
                    p.run("set", CID, key, value)
                self.assertEqual((p.state()["phase"], p.state()["ideate_done"]), ("ideate", False))

    def test_a_feature_about_spikes_is_no_spike(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row("load-alerts", gives="Spike alerts for the load graph"))))
        self.assertIn("(track=full", self.out("new", "load-alerts", ok=True))

    def test_a_spike_starts_as_a_spike(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED)
        self.assertIn("(kind=spike, track=lite", self.out("new", "spike-parser", ok=True))
        p.run("archive", "spike-parser", "--dropped", "typo")
        spike(p)
        commit(p)
        sign(p, "drop", "--reason", "later", cid="spike-parser")
        self.assertIn("(kind=spike, track=lite", self.out("new", "spike-parser", "--again", ok=True))

    def test_the_kind_is_shown(self) -> None:
        p = self.p
        p.run("new", "the-plan", "--kind", "roadmap")
        out = self.out("status", "the-plan")
        self.assertIn("kind roadmap, track full", out)
        self.assertNotIn("backlog.md", out)
        self.assertNotIn("appetite", out)
        self.assertIn("kind roadmap", self.out("status"))
        self.assertEqual(json.loads(p.run("status", "--json").stdout)[0]["kind"], "roadmap")

    def test_the_appetite_of_a_row_stays(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED)
        p.run("new", "roles", "--track", "lite")
        p.run("set", "roles", "track", "full")
        self.assertEqual(p.state("roles")["appetite"], 1)

    def test_all_that_is_set_aside_is_named(self) -> None:
        p = self.p
        p.run("new", CID)
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG)
        p.write(f"specmaker/changes/{CID}/contracts/x.json", "{}\n")
        out = self.out("set", CID, "kind", "roadmap", ok=True)
        self.assertIn("aside-backlog.md", out)
        self.assertIn("aside-contracts", out)
        self.assertFalse((p.change() / "contracts").exists())


class Answers(Case):
    def test_a_spike_leaves_the_design_alone(self) -> None:
        p = self.p
        write_area(p, "identity/session", "AUTH")
        commit(p)
        merge(p)
        planned(p, "the-plan", SPIKED)              # archived on this branch, and not on main yet
        spike(p)
        answered(p)
        page = p.tmp / "docs/design/app/identity/session.md"
        before = page.read_text()
        page.write_text(before.replace("SHALL", "MAY", 1))
        commit(p, "answer")
        verify_sprint(p, cid="spike-parser")
        says = "a spike changes no product code and no page of the design: revert docs/design/app/identity/session.md"
        self.assertIn(says, self.ask_spike(ok=False))
        page.write_text(before)
        commit(p, "back")
        pm = p.tmp / "specmaker/project.md"
        kept = pm.read_text()
        pm.write_text(kept.replace("\n## Shared Paths\n", "\n## Shared Paths\n\n- `ci`\n"))
        commit(p, "a shared path")
        verify_sprint(p, cid="spike-parser")
        self.assertIn("revert specmaker/project.md (shared paths)", self.ask_spike(ok=False))
        pm.write_text(kept)
        commit(p, "back again")
        p.sh("git checkout -q main")                # what a teammate edits on main is not the spike's
        page.write_text(before.replace("SHALL", "MUST", 1))
        commit(p, "main")
        p.sh("git checkout -q feat && git merge -q main && git checkout -q main")
        page.write_text(before.replace("SHALL", "WILL", 1))
        commit(p, "main goes on")
        p.sh("git checkout -q feat")
        verify_sprint(p, cid="spike-parser")
        self.ask_spike(ok=True)

    def test_another_draft_signs_its_own_row(self) -> None:
        p = self.p
        spike(p, experiment=EXPERIMENT.replace("| import |", "| roles |"))
        p.run("new", "roles", "--track", "lite")
        f = p.tmp / "docs/design/roadmap.md"
        f.write_text(f.read_text().rstrip("\n") + "\n" + row("roles"))
        answered(p, said="loads")
        commit(p, "answer")
        verify_sprint(p, cid="spike-parser")
        self.assertNotIn("its row is still as it was signed", self.ask_spike())

    def test_the_old_need_is_no_new_spike(self) -> None:
        p = self.p
        two = row("spike-other", gives="Spike: another")
        planned(p, "the-plan", roadmap(milestone("m1", row("spike-parser", gives="Spike: streaming"), two, row("import", needs="spike-parser, spike-other"))))
        spike(p)
        answered(p, said="unclear")
        commit(p, "answer")
        verify_sprint(p, cid="spike-parser")
        self.assertIn("'import' needs this spike, and its answer is unclear", self.ask_spike(ok=False))

    def test_a_second_run_keeps_the_rows_of_the_first(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED)
        spike(p)
        answered(p, said="loads")
        set_row(p, "import", row("import", needs="spike-parser", sprints=6))
        commit(p, "answer")
        reviews(p, "spike-parser")
        verify_sprint(p, cid="spike-parser")
        sign(p, "sprint", "1", cid="spike-parser")
        self.assertRegex(self.out("ask", "spike-parser", "drop", "--reason", "x", ok=True), "rows of the roadmap that stay signed: import;")
        p.run("cr", "add", "spike-parser", "--title", "again", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "yes", cid="spike-parser")
        p.run("amend", "spike-parser", "--cr", "CR-001", "--to", "propose", "--reason", "r")
        f = p.record("spike-parser")
        f.write_text(f.read_text().replace("made-up file of 2 GB", "made-up file of 3 GB"))
        p.run("phase", "spike-parser", "accredit")
        reviews(p, "spike-parser")
        p.run("phase", "spike-parser", "scrum")
        commit(p)
        p.run("phase", "spike-parser", "sprint", "--agreed", "yes")
        p.run("sprint-start", "spike-parser", "1")
        sprints = p.change("spike-parser") / "sprints"
        (sprints / "sprint-01-run2.md").write_text((sprints / "sprint-01.md").read_text())
        b = p.change("spike-parser") / "backlog.md"
        b.write_text(b.read_text().replace("- [ ]", "- [x]"))
        commit(p)
        verify_sprint(p, cid="spike-parser")
        self.ask_spike(ok=True)
        f.write_text(f.read_text().replace("Result: loads", "Result: streams"))              # another answer takes the row back
        self.assertIn("the result 'streams' doesn't change import: put the row back", self.ask_spike(ok=False))
        set_row(p, "import", row("import", needs="spike-parser", sprints=4))
        commit(p, "back")
        reviews(p, "spike-parser")
        verify_sprint(p, cid="spike-parser")
        self.assertIn("sprints 6 -> 4", self.ask_spike(ok=True))

    def test_the_links_of_an_answer_are_checked(self) -> None:
        p = self.p
        spike(p)
        answered(p)
        f = p.record("spike-parser")
        f.write_text(f.read_text().replace("Measured 40 MB", "See [the plan](nowhere.md). Measured 40 MB"))
        commit(p, "answer")
        verify_sprint(p, cid="spike-parser")
        self.assertIn("nowhere.md", self.ask_spike(ok=False))

    def test_a_named_spike_is_archived_before_the_design_is_reviewed(self) -> None:
        p = self.p
        planned(p, "the-plan", SPIKED)
        spike(p)
        p.run("new", "import", "--track", "lite", "--kind", "docs")
        unknown = "| ID | Unknown | Affects | Class | Answer |\n|---|---|---|---|---|\n| U1 | Does it stream? | B-01 | spike | spike-parser answers it |\n"
        record(p, "import", {4: unknown, 8: NO_TOPICS + on_page("b", requirement("B-01"), new=True)})
        self.assertIn("waits for spike-parser, which isn't archived yet", self.out("phase", "import", "accredit", ok=False))


class Shown(Case):
    def test_a_row_that_another_signature_changed_is_shown(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row(CID))))
        p.run("new", CID)
        approved(p)
        spike(p, experiment=EXPERIMENT.replace("| import |", f"| {CID} |"))
        set_row(p, CID, row(CID, needs="spike-parser", sprints=2))
        answered(p, said="loads")
        commit(p, "answer")
        reviews(p, "spike-parser")
        verify_sprint(p, cid="spike-parser")
        self.finish_spike()
        p.run("archive", "spike-parser")
        commit(p)
        merge(p)
        out = self.out("ask", CID, "design")
        self.assertIn("sprints 1 -> 2", out)
        self.assertIn("before: Needs: none", out)

    def test_impact_reads_the_master_and_the_open_work(self) -> None:
        p = self.p
        write_area(p, "identity/session", "AUTH")
        commit(p)
        planned(p, "the-plan", SPIKED)
        p.run("new", "other", "--track", "lite", "--kind", "docs")
        record(p, "other", {8: NO_TOPICS + on_page("identity/session", requirement("AUTH-01", change="modified"))})
        p.run("new", CID)
        empty = self.out("impact", CID, ok=True)
        self.assertIn(f"impact {CID} --reqs", empty)
        self.assertIn("- roles: Gives roles", empty)
        out = self.out("impact", CID, "--reqs", "AUTH-01,AUTH-77", ok=True)
        self.assertRegex(out, r"\| AUTH-01 \| AUTH-01\.1")
        self.assertIn("AUTH-77 (unknown)", out)
        self.assertIn("- other: AUTH-01", out)

    def test_an_ended_change_is_not_compared_with_the_roadmap(self) -> None:
        p = self.p
        docs_to_retro(p, "words", NO_TOPICS + on_page("a", requirement("A-01"), new=True))
        p.run("archive", "words")
        commit(p)
        planned(p, "the-plan", roadmap(milestone("m1", row("words"), row("next", needs="words"))))
        p.run("audit", "--allow-unsigned")


if __name__ == "__main__":
    unittest.main()
