"""Docs and code layout: walkthrough replays, word budgets, module layers, tidiness.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    NO_TOPICS,
    PACKAGE,
    REPO,
    SPECMAKER,
    Project,
    commit,
    on_page,
    record,
    requirement,
    reviews,
    sign,
    start,
    write_area,
)

from ayuna_specmaker import roadmap
from ayuna_specmaker.hosts import HOSTS
from ayuna_specmaker.model.record import parse_record
from ayuna_specmaker.system import contracts as system_contracts
from ayuna_specmaker.system import map as system_map


class Walkthroughs(unittest.TestCase):
    """The walkthroughs in docs/ show real command output: a test replays each story and every output
    block must still match. docs/walkthrough-system.md also shows component and roadmap blocks, which
    must stay valid as the formats evolve, and every command a walkthrough shows must exist."""

    DOC = REPO / "docs" / "walkthrough-system.md"

    def blocks(self, lang: str) -> list:
        return re.findall(r"```" + lang + r"\n(.*?)```", self.DOC.read_text(), re.DOTALL)

    def test_blocks_parse_cleanly(self) -> None:
        md = self.blocks("markdown")
        roadmaps = [b for b in md if b.startswith("# Roadmap")]
        parts = [b for b in md if "### Component:" in b]
        self.assertTrue(roadmaps and len(parts) >= 4, "the walkthrough lost a component or roadmap block")
        for b in roadmaps:
            ms, rep = roadmap.parse_roadmap(b)
            self.assertEqual(rep.errors, [], b)
            self.assertTrue(all(m.goal and m.features for m in ms))
        for b in parts:
            text = b if b.startswith("## ") else "## Page: components.md\n\n## Components\n\n" + b
            record = parse_record("## 8. Changes to the design\n\n" + text)
            self.assertEqual(record.odd, (), b)
            for c in (c for c in record.changes if c.block.text.startswith("### Component:")):
                component, one = system_map.read_component(c.block)
                system_map.lint_component(component, one, "walkthrough")
                self.assertEqual(one.errors, [], b)
        decls = re.findall(r"`(- [a-z0-9-]+/[a-z0-9-]+: (?:compatible|breaking[^`]*))`", self.DOC.read_text())
        self.assertTrue(decls)
        for d in decls:
            self.assertRegex(d, system_contracts.CONTRACT_DECL_RE)

    def check_replay(self, doc: Path, replay: str) -> None:
        """Every output block of `doc` is found, in order, in a fresh replay of its story (dates and commit
        hashes normalised)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("walkthroughs", REPO / "tests" / "walkthroughs.py")
        story = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(story)
        tmp = Path(tempfile.mkdtemp(prefix="specmaker-walkthrough-"))
        try:
            transcript = getattr(story, replay)(tmp / "acme-notes")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        norm = lambda t: re.sub(r"\b[0-9a-f]{10,40}\b", "HASH", re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", t))
        lines = norm(transcript).splitlines()
        stale = []
        blocks = re.findall(r"```text\n(.*?)```", doc.read_text(), re.DOTALL)
        self.assertTrue(blocks)
        for block in blocks:
            want = [ln for ln in norm(block).splitlines() if ln.strip() and ln.strip() != "..."]
            self.assertTrue(want[0].startswith("$ S "), f"output blocks start with the command: {want[0]}")
            found = False
            for first in (i for i, ln in enumerate(lines) if ln == want[0]):
                rest = iter(lines[first + 1:])
                if all(any(ln == w for ln in rest) for w in want[1:]):
                    found = True
                    break
            if not found:
                stale.append(want[0])
        self.assertEqual(stale, [], f"these output blocks in {doc.name} no longer match the replay: update the "
                                    f"doc from tests/walkthroughs.py ({replay}), or fix the regression")

    def test_system_outputs_match_a_replay(self) -> None:
        self.check_replay(self.DOC, "replay_system")

    def test_tracks_outputs_match_a_replay(self) -> None:
        self.check_replay(REPO / "docs" / "walkthrough-tracks.md", "replay_tracks")

    def test_unknowns_outputs_match_a_replay(self) -> None:
        self.check_replay(REPO / "docs" / "walkthrough-unknowns.md", "replay_unknowns")

    def test_commands_exist(self) -> None:
        sub = subprocess.run([SPECMAKER, "-h"], capture_output=True, text=True, check=False).stdout
        known = set(re.search(r"\{([a-z,\-]+)\}", sub).group(1).split(","))
        for doc in (self.DOC, REPO / "docs" / "walkthrough-tracks.md", REPO / "docs" / "walkthrough-unknowns.md"):
            used = set(re.findall(r"^\$ S ([a-z-]+)", doc.read_text(), re.MULTILINE))
            used |= set(re.findall(r"`S ([a-z-]+) ", doc.read_text()))
            self.assertTrue(used, doc.name)
            self.assertEqual(sorted(used - known), [], doc.name)


class DocsInSync(unittest.TestCase):
    """The HOW-TO command reference must cover every CLI command and option (spec <-> implementation)."""

    def test_every_command_and_option_is_documented(self) -> None:
        howto = (REPO / "docs/how-to.md").read_text()
        ref = howto[re.search(r"^## \d+\. Command reference", howto, re.MULTILINE).start():]
        top = subprocess.run([SPECMAKER, "-h"], capture_output=True, text=True, check=False).stdout
        cmds = re.search(r"\{([a-z,\-]+)\}", top).group(1).split(",")
        missing = []
        for cmd in cmds:
            if f"`{cmd}" not in ref:
                missing.append(f"command {cmd}")
            helps = [[cmd]]
            sub = subprocess.run([SPECMAKER, cmd, "-h"], capture_output=True, text=True, check=False).stdout
            m = re.search(r"\{([a-z,\-]+)\}", sub)
            if m and cmd in ("ask", "cr", "approvers"):
                helps = [[cmd, x] for x in m.group(1).split(",")]
            for h in helps:
                out = subprocess.run([SPECMAKER, *h, "-h"], capture_output=True, text=True, check=False).stdout
                for opt in set(re.findall(r"(--[a-z][a-z-]+)", out)) - {"--help"}:
                    if opt not in howto:
                        missing.append(f"option {' '.join(h)} {opt}")
        self.assertEqual(missing, [], "document these in docs/how-to.md")

    def test_the_workflow_and_the_host_settings_are_documented_as_shipped(self) -> None:
        howto = (REPO / "docs/how-to.md").read_text()
        flow = (REPO / "src/ayuna_specmaker/templates/ci-github.yml").read_text()
        self.assertIn(flow, howto)
        self.assertRegex(flow, r"uvx ayuna-specmaker@\d+\.\d+\.\d+ audit --base")     # `specmaker` on PyPI is another project
        for uses in re.findall(r"uses: (\S+)", flow):
            self.assertRegex(uses, r"@[0-9a-f]{40}$")
        for host in HOSTS:
            self.assertIn(f"| {host} |", howto)


class PhaseLoad(unittest.TestCase):
    """What an agent loads before it starts a phase: the skill's text (minus the fixed locate command) plus the
    shared files it is told to read first. Like the word budgets, a ceiling is a REVIEW TRIGGER: trim or move
    detail into on-demand references first; raise the number here, with a reason, only if the text is needed."""

    PHASE_BYTES = 30_200          # about 6,500 tokens; the heaviest phase is propose
                                  # +2,000 for the impact, the challenge, one approach and the dependency check, which propose has to know
                                  # +100 for who runs the signers-file commands; +200 for the sprint's stop rule;
                                  # +300 for the sprint's --wait and the code a person reads before signing
                                  # +2,800 for record-format.md: one format in place of five templates (HLD, LLD, ADR, spec, map)
                                  # that a phase read on top of this
                                  # +700 for ask and sign in the conventions, and the limits of lite in propose
    DESCRIPTIONS_BYTES = 5_500    # all seven descriptions together, always loaded

    def first_reads(self, text: str) -> list:
        reads = []
        for m in re.finditer(r"(?:Read|read)[^\n`]*((?:`\$SM/references/[\w./-]+`[^\n`]*)+)", text):
            reads += re.findall(r"`\$SM/(references/[\w./-]+)`", m.group(1))
        return sorted(set(reads))

    def test_phase_load_ceiling(self) -> None:
        over, seen = [], 0
        for d in sorted((REPO / "skills").iterdir()):
            text = re.sub(r"```bash\nR=\$\(git rev-parse[^\n]+\n```", "", (d / "SKILL.md").read_text())
            reads = self.first_reads(text)
            for r in reads:
                self.assertTrue((REPO / "skills/specmaker" / r).is_file(), f"{d.name} reads a missing file: {r}")
            seen += len(reads)
            total = len(text.encode()) + sum((REPO / "skills/specmaker" / r).stat().st_size for r in reads)
            if total > self.PHASE_BYTES:
                over.append(f"{d.name}: {total} bytes > {self.PHASE_BYTES}")
        self.assertGreater(seen, 8, "the first-reads pattern stopped matching: this test would pass for nothing")
        self.assertEqual(over, [], "review: trim, or move detail into an on-demand reference; never cut a rule")

    def test_descriptions_stay_small(self) -> None:
        total = sum(len(re.search(r"(?s)^---\n(.*?)\n---", (d / "SKILL.md").read_text()).group(1).encode())
                    for d in (REPO / "skills").iterdir())
        self.assertLessEqual(total, self.DESCRIPTIONS_BYTES)


class LiteRecords(unittest.TestCase):
    """The lite track has a short retro. Its template, the skill that names it and the docs must agree, and a
    docs-only change must run the whole cycle with it."""

    RETRO = REPO / "skills/specmaker-retro/assets/templates"

    def test_lite_template_is_named_and_short(self) -> None:
        text = (self.RETRO / "retro-lite.md").read_text()
        self.assertIn("retro-lite.md", (REPO / "skills/specmaker-retro/SKILL.md").read_text())
        self.assertLess(len(text.splitlines()), 20)
        self.assertLess(len(text), len((self.RETRO / "retro.md").read_text()) * 7 // 10)
        self.assertIn("retro-lite", (REPO / "docs/how-to.md").read_text())

    def test_docs_change_runs_the_whole_cycle_with_the_short_record(self) -> None:
        p = Project()
        try:
            start(p)
            write_area(p, "docs/one", "ONE")
            commit(p)
            cid = "tweak"
            p.run("new", cid, "--track", "lite", "--kind", "docs")
            record(p, cid, {8: NO_TOPICS + on_page("docs/one", requirement("ONE-02"))})
            p.run("phase", cid, "accredit")
            reviews(p, cid)
            sign(p, "design", cid=cid)
            p.run("phase", cid, "retro")
            p.run("archive", cid, ok=False)   # no retro.md yet: the short record is still required
            p.write(f"specmaker/changes/{cid}/retro.md",
                    (self.RETRO / "retro-lite.md").read_text().replace("<!-- change-id -->", cid))
            p.run("archive", cid)
            self.assertIn("ONE-02", (p.tmp / "docs/design/areas/docs/one.md").read_text())
        finally:
            p.cleanup()


class UninstallDocs(unittest.TestCase):
    """The Uninstall sections must describe what the installer and the script really do."""

    def test_documented_markers_and_options_are_real(self) -> None:
        from ayuna_specmaker.doctor import AGENTS_END, AGENTS_START
        howto = (REPO / "docs/how-to.md").read_text()
        readme = (REPO / "README.md").read_text()
        section = howto[howto.index("### 1f. Uninstall"):howto.index("## 2. Talk to specmaker")]
        r0 = readme.index("## Uninstall")
        for doc, text in (("how-to", section), ("README", readme[r0:readme.index("\n## ", r0 + 3)])):
            self.assertIn(AGENTS_START, text, f"{doc}: the managed block's start marker")
            self.assertIn(AGENTS_END, text, f"{doc}: the managed block's end marker")
        installer = (REPO / "install.sh").read_text()
        for flag in ("--uninstall", "--dry-run", "--agent", "--global", "--target"):
            self.assertIn(flag, installer, flag)
            self.assertIn(flag, section, f"how-to 1f should mention {flag}")
        self.assertIn("### 1f. Uninstall", howto)
        self.assertIn("docs/how-to.md#1f-uninstall", readme)
        # the places the docs say stay on disk are the ones the code uses
        approvals_src = (PACKAGE / "approvals/signers.py").read_text()
        for path in ("/etc/specmaker/allowed_signers", "specmaker", "allowed_signers", "SPECMAKER_ALLOWED_SIGNERS"):
            self.assertIn(path, approvals_src)
        self.assertIn("~/.cache/specmaker", section)
        self.assertIn('/ ".cache") / "specmaker"', (PACKAGE / "doctor.py").read_text())


class Brevity(unittest.TestCase):
    """Word budgets are a REVIEW TRIGGER, not a target to cut towards.

    Short skills are easier to follow and to adapt, but quality wins over the budget. When a skill
    goes over: first move detail into references/ or the HOW-TO, and remove true repetition. If the
    remaining text is needed, raise the budget here, in the same change, with a comment saying why.
    Never delete a rule, a check or a needed explanation just to pass this test."""

    BUDGET: ClassVar = {"specmaker": 990,          # core skill: a route map; recipes live in references/recipes.md;
              # +70: the four kinds, and that a request to review ends with a report: triage decides both
              # +45: ask and sign, and what the lite track is not for, which triage has to know
              # +25: the map of docs/design/ and who writes it
              # +85: impact and challenge are written down in ideate, and sections 6 to 8 wait for it
              "specmaker-ideate": 1310,
              # +175 above: the impact is confirmed before anything else, the challenger always runs, and an idea may turn into a roadmap
              # scrum holds the implementation trigger (complete tree + human plan approval): kept in full;
              # +20 for the system-map rule that breaking-contract users are updated in the same change
              # +5: tasks stay inside the approved File Boundary
              # +60: sizes, capacity, the appetite, and what older changes keep, which the planning agent has to respect (detail in sizing.md)
              # +20: capacity has to allow for code people write, which only the planning agent can ask about
              # +90: the one decision on design, plan and appetite is taken here, by signature or, on lite, in chat
              "specmaker-scrum": 1345,
              # consensus gates and LLD/HLD reconciliation (per-capability approval, drift listing);
              # +20 for declaring contract changes, which propose alone can do;
              # +90 for settling unknowns (register, probes) before the design is locked: detail in unknowns.md
              # +30: deployment and configuration values are written down, because the sprint may add nothing
              # +5: the lite track agrees its appetite here
              "specmaker-propose": 1380,   # +105: one approach by a fixed order, the security check of dependencies, impact first on lite
              # +115 for building only what was approved: the rule has to be in front of the agent that writes the code,
              # and the verifier must be handed every approved document
              # +60 for the stop rule: it only works if the agent that keeps failing has it in view
              # +50: stopping the clock when a turn ends, and handing a person the diffs they must read before signing;
              # both happen at a moment when the agent would not go back to sizing.md
              # +40: what the user accepts goes in by name, and what follows a rejection
              "specmaker-sprint": 1385,    # +70: no second approach or fallback, and findings of the security gate are fixed, not accepted
              # +15: wrong sizes and stops are retro facts
              # +25: what archive does to the master, and that nobody merges its pages by hand
              "specmaker-retro": 1095,
              # triage discipline summarised in-skill (full rules in review-protocol.md)
              # +75 for approving the plan with the verdict (one decision, same review), and when not to
              # (conditional verdicts, docs-only changes)
              "specmaker-accredit": 1175}
    DEFAULT = 1050                         # each phase skill
    CONVENTIONS = 1060                     # read by every phase; +10 for "what was approved, and nothing else",
                                           # +15: the impact and the roadmap are decided by a person too
                                           # +45 for the master (only archive changes it), the record and the drop gate,
                                           # +10 for the appetite gate, +15 for who runs `approvers add` and the sudo commands it prints (never the agent)
                                           # +65 for ask and sign with all their options, the commit of each decision, and the go-ahead on lite

    def test_word_budgets(self) -> None:
        over = []
        for d in sorted((REPO / "skills").iterdir()):
            # the one-line locate command is fixed plumbing, identical in every skill: it is not guidance
            text = re.sub(r"```bash\nR=\$\(git rev-parse[^\n]+\n```", "", (d / "SKILL.md").read_text())
            words = len(text.split())
            limit = self.BUDGET.get(d.name, self.DEFAULT)
            if words > limit:
                over.append(f"{d.name}/SKILL.md: {words} words > {limit}")
        conv = len((REPO / "skills/specmaker/references/conventions.md").read_text().split())
        if conv > self.CONVENTIONS:
            over.append(f"conventions.md: {conv} words > {self.CONVENTIONS}")
        self.assertEqual(over, [], "review: move detail into references/ or the HOW-TO; if the text is needed, "
                                   "raise the budget with a reason (see this class's docstring). Never cut guidance to pass.")


class CodeLayout(unittest.TestCase):
    """The rules live in one package, ayuna_specmaker. Like the word budgets, the
    size limits are a REVIEW TRIGGER: split a module along a real seam, or raise its limit here
    with a reason. The layer order keeps imports one-way, so there are no import cycles."""

    CORE = PACKAGE
    MODULE_LINES = 900                   # the signing core (approvals) is the largest by nature
    # lower layers never import higher ones
    LAYERS: ClassVar = ["markdown", "util", "model.blocks", "model.state", "workspace", "files", "model.ledger", "model.record",
              "model.design_files", "model.header", "model.master", "model.oldrecords", "model.attempts", "specs", "git.states",
              "git.history", "git.compare", "git.restore", "git.without", "approvals.signers", "approvals.signature",
              "approvals.statement", "approvals.mode", "evidence.code", "evidence.results", "system.map", "system.delta",
              "system.contracts", "system.check", "model.parts", "roadmap", "rows", "sizing", "unknowns", "spikes", "plan_order",
              "documents", "backlog", "gates", "checks.master", "checks.changes", "checks.challenge", "checks.template",
              "checks.impact", "checks.experiment", "checks.dependencies", "checks.record", "checks.verifier", "hosts", "doctor",
              "model.versions", "checks.reviews", "checks.lite", "requests", "approvals.verify", "needs", "checks.sprint",
              "checks.accreditation", "phases", "trace", "asks.common", "checks.closing", "asks.decisions", "asks.shown",
              "asks.design", "asks.agreed", "asks.rewind", "checks.scanners", "asks.sprint", "audit.project", "audit.statements",
              "audit.rules", "audit.pages", "audit.pull_request", "audit.merged", "audit.report", "commands.approvers",
              "commands.attempt", "commands.audit", "commands.changes", "commands.finish", "asks.drop", "commands.archive",
              "commands.ask", "kinds", "commands.lifecycle", "commands.records", "commands.setup", "commands.sign",
              "commands.sprint", "commands.status", "cli"]

    def modules(self) -> dict:
        return {".".join(f.relative_to(self.CORE).with_suffix("").parts): f
                for f in sorted(self.CORE.rglob("*.py")) if not f.name.startswith("__")}

    def test_sizes(self) -> None:
        over = [f"{name}: {len(f.read_text().splitlines())} lines" for name, f in self.modules().items()
                if len(f.read_text().splitlines()) > self.MODULE_LINES]
        self.assertEqual(over, [], "review: split the module along a real seam, or raise the limit with a reason")

    def test_ruff_finds_nothing(self) -> None:
        r = subprocess.run([sys.executable, "-m", "ruff", "check", "--output-format", "concise"], cwd=REPO,
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, "run `uv run ruff check --fix`\n" + r.stdout + r.stderr)

    def test_test_files_stay_small(self) -> None:
        """Tests are split by feature so an edit loads one small file, not a 3,000-line one. Same rule as
        modules: split along a real seam, or raise the limit here with a reason."""
        tests = REPO / "tests"
        limits = {"support.py": 420}
        over = [f"{f.name}: {len(f.read_text().splitlines())} lines > {limits.get(f.name, 700)}"
                for f in sorted(tests.glob("*.py"))
                if f.name != "walkthroughs.py" and len(f.read_text().splitlines()) > limits.get(f.name, 700)]
        self.assertEqual(over, [])
        # every test lives in a test_*.py file that unittest discovers
        self.assertFalse((tests / "test_specmaker.py").exists(), "the old monolithic test file is back")

    def test_imports_follow_the_layers(self) -> None:
        import ast
        mods = self.modules()
        self.assertEqual(sorted(mods), sorted(self.LAYERS), "add the new module to LAYERS")
        rank = {m: i for i, m in enumerate(self.LAYERS)}
        upward = []
        for name, f in mods.items():
            pkg = name.split(".")[:-1]
            for node in ast.walk(ast.parse(f.read_text())):
                targets = []
                if isinstance(node, ast.Import):          # import ayuna_specmaker.x
                    targets = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level:                        # from .x import y / from . import x
                        base = ["ayuna_specmaker"] + pkg[:len(pkg) - (node.level - 1)]
                    else:                                 # from ayuna_specmaker.x import y
                        base = []
                    mod = base + (node.module.split(".") if node.module else [])
                    targets = [".".join(mod)] + [".".join(mod + [a.name]) for a in node.names]
                for t in targets:
                    t = t[len("ayuna_specmaker."):] if t.startswith("ayuna_specmaker.") else None
                    if t in rank and rank[t] >= rank[name]:
                        upward.append(f"{name} imports {t}")
        self.assertEqual(upward, [])


class Tidiness(unittest.TestCase):
    """Markdown stays tidy and every skill can locate the shared script."""

    def markdown_files(self) -> list:
        return [p for p in REPO.rglob("*.md") if ".git" not in p.parts]

    def test_no_empty_or_unclosed_code_blocks(self) -> None:
        problems = []
        for p in self.markdown_files():
            text = p.read_text()
            fences = re.findall(r"(?m)^[ \t]*(`{3,}|~{3,})", text)
            if len(fences) % 2:
                problems.append(f"{p.relative_to(REPO)}: unclosed code block")
            for m in re.finditer(r"(?ms)^[ \t]*```[\w-]*\n(.*?)^[ \t]*```", text):
                if not m.group(1).strip():
                    problems.append(f"{p.relative_to(REPO)}:{text[:m.start()].count(chr(10)) + 1}: empty code block")
        self.assertEqual(problems, [])

    def test_every_skill_locates_the_script(self) -> None:
        snippets = {}
        for d in sorted((REPO / "skills").iterdir()):
            m = re.search(r"```bash\n(R=\$\(git rev-parse[^\n]+)\n```", (d / "SKILL.md").read_text())
            self.assertIsNotNone(m, f"{d.name}: locate command missing")
            snippets[d.name] = m.group(1)
        self.assertEqual(len(set(snippets.values())), 1, "locate command differs between skills")
        # the locate command and doctor's list of install folders name the same places
        src = (PACKAGE / "doctor.py").read_text()
        body = src[src.index("def skill_roots"):src.index("return uniq")]
        doctor_dirs = set(re.findall(r'(?:project|home|cfg) / "([^"]+)"', body))
        snip = next(iter(snippets.values()))
        locate_dirs = set(re.findall(r'"\$(?:R|HOME|\{XDG_CONFIG_HOME:-\$HOME/\.config\})/([^"]+?)/specmaker"', snip))
        locate_dirs |= {"opencode/skills"} if "/opencode/skills/specmaker" in snip else set()
        plain = {d for d in doctor_dirs if d.endswith("skills") and "plugins" not in d and "cache" not in d}
        self.assertEqual(sorted(plain - locate_dirs), [], "doctor knows install folders the locate command misses")
        self.assertEqual(sorted(d for d in locate_dirs - plain if d != "opencode/skills"), [],
                         "the locate command tries folders doctor does not check")
        tmp = Path(tempfile.mkdtemp(prefix="specmaker-locate-"))
        try:
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            subprocess.run(["bash", str(REPO / "install.sh")], cwd=tmp, check=True, capture_output=True)
            (tmp / "src/deep").mkdir(parents=True)
            env = {k: v for k, v in os.environ.items() if k not in ("SPECMAKER_HOME", "CLAUDE_SKILL_DIR")}
            for name, snip in snippets.items():
                out = subprocess.run(["bash", "-c", snip], cwd=tmp / "src/deep", capture_output=True, text=True,
                                     env=env, check=False).stdout.strip()
                self.assertEqual(out, ".agents/skills/specmaker", name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
