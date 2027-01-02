"""Replays the walkthroughs in docs/ on a copy of examples/acme-notes and returns their transcripts.

Every command output a walkthrough shows comes from one of these runs, and the test suite checks that the
doc still matches it. Decisions are unsigned so the runs need nobody, and stubs of `buf` and `trivy` on PATH stand
in for the real tools. Not a test module itself: tests/test_docs_and_layout.py calls the replay_* functions.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import forked
from support import report

REPO = Path(__file__).resolve().parent.parent
R = SimpleNamespace(w=Path(), env={}, log=[])   # the run in progress


def sh(cmd):
    return subprocess.run(cmd, shell=True, cwd=R.w, check=True, capture_output=True, text=True, env=R.env).stdout


def S(*args, show=True, ok=True):
    r = forked.run(list(args), R.w, R.env)
    if ok and r.returncode:
        raise RuntimeError(f"failed: S {' '.join(args)}\n{r.stdout}\n{r.stderr}")
    if not ok and not r.returncode:
        raise RuntimeError(f"expected a failure: S {' '.join(args)}\n{r.stdout}")
    if show:
        shown = " ".join(f'"{x}"' if " " in x else x for x in args)
        R.log.append(f"$ specmaker {shown}\n{(r.stdout + r.stderr).rstrip()}\n")
    return r.stdout + r.stderr


def write(rel, text):
    p = R.w / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text).lstrip("\n"))


def commit(msg):
    sh(f"git add -A && git commit -qm {msg!r}")


def mark(title):
    R.log.append(f"#### {title}\n")


def run_name(cid, n):
    """sprint-02, and sprint-02-run2 when the sprint starts again after an interruption."""
    run = json.loads((R.w / f"specmaker/changes/{cid}/change.json").read_text())["sprints"][str(n)]["run"]
    return f"sprint-{n:02d}" + (f"-run{run}" if run > 1 else "")


def fill_in(rel, answers):
    """Replaces the comments that a pre-filled file still holds: {start of the line: answer}."""
    f = R.w / rel
    text = f.read_text()
    for start, answer in answers.items():
        text, n = re.subn(rf"(?sm)^{re.escape(start)}\s*<!--.*?-->.*?$", lambda _, s=start, a=answer: f"{s} {a}".replace("\n ", "\n"), text, count=1)
        if not n:
            raise RuntimeError(f"{rel} has no empty field '{start}'")
    f.write_text(text)


def built(cid, n, tldr, demo, show=False):
    """Each story is reported as finished with `next --done`; then the agent completes the sprint file."""
    c = f"specmaker/changes/{cid}/"
    for _, text in re.findall(r"(?ms)^#{3,4} (S\d+) (.*?)(?=^#|\Z)", (R.w / c / "backlog.md").read_text()):
        if tasks := re.findall(r"- \[ \] (T[\d.]+)", text):
            S("next", cid, "--brief", "--done", *tasks, show=show)
    fill_in(f"{c}sprints/{run_name(cid, n)}.md", {
        "> **TL;DR**": tldr, "- Manually verified scenarios:": "none", "- Known issues carried forward:": "none", "## Demo\n\n": demo})


def lite_retro(cid, shipped, lesson="none: nothing surprised us"):
    S("phase", cid, "retro", show=False)
    fill_in(f"specmaker/changes/{cid}/retro.md", {
        "> **TL;DR**": shipped, "- Shipped:": shipped, "- Drift:": "none on the pages it touches", "- Lesson:": lesson})
    commit(f"{cid}: retro")


def full_retro(cid, tldr, outcome, helped="The probe and the short sprint.", hurt="Nothing.", lessons="None."):
    f = f"specmaker/changes/{cid}/retro.md"
    fill_in(f, {"> **TL;DR**": tldr, "## Outcome\n\n": outcome, "- Stories sized wrong, and why:": "none"})
    text = (R.w / f).read_text()
    for head, said in (("What Helped", helped), ("What Hurt", hurt), ("Lessons and Actions", lessons)):
        text = re.sub(rf"(?s)## {head}\n.*?(?=\n## )", lambda _, h=head, s=said: f"## {h}\n\n{textwrap.dedent(s).strip()}\n", text)
    (R.w / f).write_text(text)


def verify(cid, n, show=False):
    """The gates, and the verifier's report about the code they saw."""
    code = re.search(r"^Code: (\w+)", S("gates", cid, str(n), show=show), re.MULTILINE)[1]
    told = re.search(r"<!-- inputs: (\{.*\}) -->", (R.w / f"specmaker/changes/{cid}/reviews/instructions/{run_name(cid, n)}-verification.md").read_text())
    x = json.loads(told[1])
    proven = "".join(f"| {sc} | code:specmaker/project.md:1 | test_{sc.replace('-', '_')} | yes | passed |\n" for sc in x.get("scenarios", ()))
    parts = "".join(f"| as designed | record {y} | code:src | match |\n" for y in x.get("parts", ()))
    write(f"specmaker/changes/{cid}/reviews/{run_name(cid, n)}-verification.md",
          f"# Verification: sprint {n}\n- Isolation: full\n- Code: {code}\n\n| Scenario | Implemented at | Test | Test is meaningful | Result |\n|---|---|---|---|---|\n{proven}\n"
          f"## Design conformance\n\n| Design says | Source | Built at | Result |\n|---|---|---|---|\n{parts}| as designed | doc:record#8 | code | match |\n\n"
          "## Findings\n\nNone above a Nit.\n\nVerdict: PASS\n")


def review(cid, show=False):
    """One review round: every reviewer that the script names marks every item on its list and finds nothing."""
    out = S("check", cid, "design", "--prepare-review", show=show)
    folder = f"specmaker/changes/{cid}/reviews/"
    version = json.loads((R.w / folder / f"design-r{re.search(r'^round (\d+)', out, re.MULTILINE)[1]}.json").read_text())
    for name in re.findall(r"-> reviews/(\S+)", out):
        write(folder + name, report(version["fingerprint"], tuple(version["changed"]), "stronger", name=name, folder=R.w / folder))
        if name.endswith("comprehension.md"):
            S("ledger", cid, "--kind", "answer", "--ref", f"{name[:-3]}#paraphrase", "Yes, that is what I meant.", show=False)


def decide(cid, *ask, show=False, read=False):
    """The agent asks, Alex answers in chat, and the decision is committed on its own."""
    S("ask", cid, *ask, show=show)
    commit(f"{cid}: ready to decide")
    S("sign", cid, "--approve", "--by", "Alex", *(["--code-read"] if read else []), show=show)
    commit(f"{cid}: {ask[0]} approved")


def record(cid, sections):
    """Fills the record that `new` created: {number: text}. The header stays as the script wrote it. The user confirms
    section 2 before the rest is there."""
    f = R.w / f"docs/design/decisions/{cid}.md"
    head = f.read_text().split("## 1.")[0]
    problem = re.search(r"(?s)### Problem\n.*?(?=\n### )", textwrap.dedent(sections[1]))[0]
    impact = textwrap.dedent(sections[2]).strip()
    if sections.get(8) and "| Component |" not in impact:
        f.write_text(head + "\n".join(f"## {n}. {TITLES[n]}\n\n{textwrap.dedent(text).strip()}\n" for n, text in sorted(sections.items())))
        impact = with_table(cid, impact)
        sections = {**sections, 2: impact}
    if IMPACT.get(cid) != impact:
        f.write_text(f"{head}## 1. Why\n\n{problem}\n\n## 2. Impact\n\n{impact}\n")
        S("impact", cid, "--confirm", "Yes, that is all it touches.", show=cid in SHOWN)
        IMPACT[cid] = impact
    f.write_text(head + "\n".join(f"## {n}. {TITLES[n]}\n\n{textwrap.dedent(text).strip()}\n" for n, text in sorted(sections.items())))


def with_table(cid, impact):
    """Section 2 with the rework table: what the change builds is rework, and the rest isn't affected, for the reason in ROWS."""
    from ayuna_specmaker.documents import boundary_paths
    from ayuna_specmaker.model.workspace import Workspace
    from ayuna_specmaker.ready import built_components
    from ayuna_specmaker.rework import HEAD, signed_works, wanted
    from ayuna_specmaker.system.delta import effective_system
    from ayuna_specmaker.system.map import owners_of
    c = Workspace(R.w / "specmaker").change(cid)
    mine = {*built_components(c), *(owners_of(boundary_paths(c), effective_system(c)[0]) if c.kind == "code" else ())}
    rows = []
    for w in wanted(c, signed_works(c.ws)):
        said = ("rework", "in this change") if w.component in mine else ("not affected", ROWS.get((cid, w.component), "?"))
        rows.append(f"| {w.component} | {w.where} | {'; '.join(w.because)} | {said[0]} | {said[1]} |")
    text, keep, rest = impact.partition("### Must keep working")
    return text.rstrip() + "\n\n" + "\n".join([HEAD, "|---|---|---|---|---|", *rows]) + "\n\n" + keep + rest if rows else impact


# (change, component) -> why it isn't affected
ROWS = {("describe-parts", "notes-api"): "only its description is narrower, code:src/notes/session.py:1"}
IMPACT: dict = {}          # change -> the section 2 that the user confirmed
SHOWN = ("extract-notes-core", "share-notes")      # where the confirmation is part of the story
CHALLENGE = ("| Requirement | Goal | Without it | Simpler or existing option checked | Outcome |\n|---|---|---|---|---|\n"
             "| G1, {goal} | G1 | {without} | {checked} | Kept |\n{rows}\nContradictions: none")


def challenge(goal, changes, without="Nothing in the project does it", checked="Looked through `src/`: none found"):
    ids = re.findall(r"### Requirement: \[([A-Z0-9-]+)\] (.*)", changes)
    rows = "".join(f"| {rid}, {title.lower()} | G1 | {without} | {checked} | Kept |\n" for rid, title in ids)
    return CHALLENGE.format(goal=goal.rstrip("."), without=without, checked=checked, rows=rows)


TITLES = {1: "Why", 2: "Impact", 3: "Challenge", 4: "Unknowns and risks", 5: "Approach", 6: "Decisions", 7: "Build",
          8: "Changes to the design"}
NO_DECISION = """
    None: the design leaves no choice open.

    New dependencies or services: none

    Touches login, secrets, personal data or payments: no
    """


def fill(cid, tldr, goal, approach, tests, files, changes, impact="None: nothing that exists changes.",
         decisions=NO_DECISION, contracts="", skip_specs=False):
    """The record of a small change, filled in."""
    if not (R.w / f"specmaker/changes/{cid}").is_dir():
        S("new", cid, "--track", "lite", show=False)
    if skip_specs:
        S("set", cid, "skip_specs", "true", show=False)
    boundary = "\n".join(f"| `{path}` | {what} | P1 | |" for path, what in files.items())
    record(cid, {
        1: f"> **TL;DR** {tldr}\n\n### Problem\n\n{tldr}\n\n### Goals\n\n- G1: {goal}\n\n### Non-goals\n\n- Anything else.",
        2: impact, 3: challenge(goal, changes), 4: "None: every part was read or tried before.", 5: approach + ("\n\n    No behaviour change: every command answers as before." if skip_specs else ""), 6: decisions,
        7: f"### Test strategy\n\n{tests}\n\n" + (f"### Contracts\n\n{contracts}\n\n" if contracts else "")
           + f"### File boundary\n\n| Path | C/M/D | Phase | Note |\n|---|---|---|---|\n{boundary}",
        8: changes})


PAGING = {
    1: """
    > **TL;DR** Search returns results a page at a time. The response message changes shape, which breaks every caller.

    ### Problem
    Large accounts get thousands of hits in one response.

    ### Users
    People with many notes.

    ### Goals
    - G1: large accounts get an answer of a bounded size.

    ### Non-goals
    - NG1: ranking the hits.

    ### Success measures
    No response with more than 50 hits.

    ### Constraints and assumptions
    Both parts are released together.
    """,
    2: "Changes the contract search-proto/search in `proto/acme/search/v1/search.proto`, and its one caller, `apps/search/search.py`.\n\n"
       "### Must keep working\n\n- SRCH-01.1: a matching note is found",
    3: challenge("a bounded answer", "", "Large accounts wait seconds, or time out", "A fixed limit without pages: the other hits could never be seen"),
    4: "### Unknowns\n\nNone: the API has one caller, and its code was read.\n\n### Risks\n\nNone beyond the breaking change (D1).",
    5: "### Solution\n\n`SearchResponse` returns `hits` with a `next_page` token.\n\n### Alternatives\n\nA fixed limit without pages: "
       "the rest of the hits could never be seen.\n\n### Settled for propose\n\nPages of 50 hits.\n\n"
       "No behaviour change: no requirement says how many hits one answer holds; that is in the contract, and D1 decides it",
    6: NO_DECISION,
    7: """
    ### Test strategy
    `buf breaking` compares with main and is expected to report the change that D1 decides.

    ### Migration and rollout
    None: no data changes, and both parts ship together.

    ### Phases
    One phase.

    ### File boundary
    | Path | C/M/D | Phase | Note |
    |---|---|---|---|
    | `proto/acme/search/v1/search.proto` | M | P1 | |
    | `apps/search/search.py` | M | P1 | |
    """}

PAGING_DECISION = """
    ### D1: Page the search response

    - Why: large accounts return thousands of hits in one response, and there is only one caller, which changes in
      this change.
    - Decided by: Alex
    - Consequences: search-service is updated in the same change.
    - Supersedes: none
    - Costly to reverse: yes

    #### Option 1: page the response
    One API, but it breaks every caller.

    #### Option 2: add a second RPC and keep the old one
    Nothing breaks, but there are two APIs to keep forever.

    New dependencies or services: none

    Touches login, secrets, personal data or payments: no
    """


def ideate_first(cid, sections):
    """Sections 1 to 5 in ideate, then the whole record. Leaves the change in propose."""
    record(cid, {n: text for n, text in sections.items() if n <= 5} | {6: "", 7: "", 8: ""})
    review(cid)
    S("phase", cid, "propose", show=False)
    record(cid, sections)


def block(page, title):
    """The text of a block of the master, without the line of the script."""
    return page.split(f"### {title}\n", 1)[1].split("Last changed by", 1)[0].strip() + "\n"


def reviewed(cid):
    S("phase", cid, "accredit", show=False)
    review(cid)
    S("phase", cid, "scrum", show=False)


def plan(cid, backlog):
    write(f"specmaker/changes/{cid}/backlog.md", backlog)


def sprint(cid, code, show_gates=False, agreed=True):
    if agreed:
        S("phase", cid, "sprint", "--agreed", "Yes, build it", show=False)
    commit(f"{cid}: design and plan")
    S("sprint-start", cid, "1", show=False)
    for rel, text in code.items():
        write(rel, text)
    built(cid, 1, f"{cid} works.", "Run `python3 -m unittest`.")
    commit(f"{cid}: sprint 1")
    verify(cid, 1, show=show_gates)


def finish(cid, show_archive=False, full=False):
    decide(cid, "sprint", "1", read=True)
    if full:
        S("phase", cid, "retro", show=False)
        full_retro(cid, "Shipped as planned.", "G1 is met.")
        commit(f"{cid}: retro")
    else:
        lite_retro(cid, f"{cid}, as planned")
    S("archive", cid, show=show_archive)
    commit(f"archive {cid}")


TEST = "- test: `python3 -m pytest -q --junitxml=build/tests.xml tests` -> `build/tests.xml`"


def own_gates(name, *lines):
    """A person writes the gates of a new component into project.md, after those of the project."""
    pm = R.w / "specmaker/project.md"
    text = "\n".join((f"### {name}", "", *lines))
    pm.write_text(pm.read_text().replace("\n## Shared Paths", f"\n{text}\n\n## Shared Paths"))
    commit(f"project.md: gates of {name}")


def start(work: Path, areas: str = "") -> None:
    """Acme Notes after walkthrough 1: a fresh git copy of the example."""
    R.w, R.log = work, []
    R.env = dict(os.environ, PATH=f"{work}/.bin{os.pathsep}{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}")
    if R.w.exists():
        shutil.rmtree(R.w)
    shutil.copytree(REPO / "examples/acme-notes", R.w)
    sh("git init -q -b main && git config user.email alex@example.com && git config user.name Alex")
    for tool in ("buf", "trivy"):
        write(f".bin/{tool}", "#!/bin/sh\nexit 0\n")
        os.chmod(R.w / f".bin/{tool}", 0o755)
    IMPACT.clear()
    write(".gitignore", (R.w / ".gitignore").read_text() + ".bin/\n")
    pm = R.w / "specmaker/project.md"
    pm.write_text(pm.read_text().replace("- SESS: notes-api/identity/session\n", "- SESS: notes-api/identity/session\n" + areas).replace(
        "\n## Definition of Ready", "- security: `trivy fs --exit-code 1 .` ignores `.trivyignore`\n\n## Definition of Ready"))
    commit("acme notes")


ROADMAP = """
    # Roadmap

    Acme Notes grows from one service into a small system.

    ## Milestone: m1-shared-core
    - Goal: note storage is a library that the API and later parts share.

    | Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
    |---|---|---|---|---|---|---|
    | extract-notes-core | One note store for every part | Must | none | | Medium | 1 |

    ## Milestone: m2-search
    - Goal: users find their notes by text.

    | Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
    |---|---|---|---|---|---|---|
    | reindex-tool | Operators rebuild the index after a restore | Should | search-service | It calls the service's API | Low | 1 |
    | search-service | Search by text | Must | extract-notes-core, search-contracts | It reads the store and answers the contract | Medium | 1 |
    | search-contracts | The search API, defined once | Must | none | | High | 1 |

    ## Milestone: m3-admin
    - Goal: operators manage accounts from a command line tool.

    | Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
    |---|---|---|---|---|---|---|
    | admin-cli | Accounts without touching the database | Could | extract-notes-core | It reads notes through the library | Low | 2 |
    """
ROADMAP_RECORD = {
    1: """
    > **TL;DR** Users can't find their notes, and operators edit the database by hand. Five features in three milestones.

    ### Problem
    Users scroll to find a note. Operators fix accounts in the database.

    ### Users
    People with many notes; the two operators.

    ### Goals
    - G1: a user finds a note by its words.
    - G2: operators never open the database.

    ### Non-goals
    - NG1: sharing notes.

    ### Success measures
    Searches that end with an opened note: more than half.

    ### Constraints and assumptions
    One repository; each part is released on its own.
    """,
    2: "The API of today reads and writes notes itself. `src/notes/` will use a library for that; sessions stay as they are.",
    3: """
    | Feature | Goal | Without it | Simpler or existing option checked | Outcome |
    |---|---|---|---|---|
    | extract-notes-core | G1, G2 | Search and the admin tool each read notes in their own way | Copying the store: two versions to keep alike | Kept |
    | search-contracts | G1 | Each caller writes its own client | The OpenAPI file of the service: it covers one language | Kept |
    | search-service | G1 | Users scroll | A filter in the client: it loads every note first | Kept |
    | reindex-tool | G1 | After a restore, search finds nothing | Restarting the service: it doesn't rebuild | Kept |
    | admin-cli | G2 | Accounts are fixed by hand | None found in `src/` | Kept |

    Contradictions: none
    """,
    4: "### Unknowns\n\nNone: each part was tried in a prototype last month.\n\n### Risks\n\nThe API may still change while search is built.",
    5: "### Solution\n\nFirst the shared library, then search on top of it, then the tools.\n\n### Alternatives\n\nOne large change: nobody could "
       "review it.\n\n### Settled for propose\n\nOne repository, one library for notes."}


def replay_system(work: Path) -> str:
    """docs/use-cases/growing-system.md: Acme Notes grows into a system, planned with a roadmap."""
    start(work, "- NOTE: notes-core/notes/storage\n- SRCH: search-service/notes/search\n")

    # ---------------------------------------------------------------- 1. roadmap and map
    mark("roadmap and map")
    S("new", "plan-system", "--kind", "roadmap", "--title", "From one service to a small system")
    write("docs/design/roadmap.md", ROADMAP)
    record("plan-system", ROADMAP_RECORD)
    S("roadmap")
    review("plan-system")
    decide("plan-system", "design", show=True)
    S("archive", "plan-system")
    commit("archive plan-system")
    pm = R.w / "specmaker/project.md"
    pm.write_text(pm.read_text().replace("\n## Definition of Ready", "\n## Shared Paths\n\n" + "".join(
        f"- `{x}`\n" for x in ("README.md", "AGENTS.md", ".gitignore", "tests/")) + "\n## Definition of Ready"))
    commit("project.md: shared paths")
    S("new", "describe-parts", "--track", "lite", "--kind", "docs", show=False)
    S("set", "describe-parts", "skip_specs", "true", show=False)
    record("describe-parts", {
        1: "> **TL;DR** The service is one part of the repository, not all of it.\n\n### Problem\n\nMore parts are coming.\n\n### Goals\n\n"
           "- G1: the repository has room for more parts.\n\n### Non-goals\n\n- Moving code.",
        2: "None: a description.", 3: "Contradictions: none", 4: "None: the folders were read.", 6: NO_DECISION, 8: """
        - Interfaces: N/A: nothing changes

        ## Page: notes-api/index.md

        ## Component

        ### Component: notes-api
        Change: modified

        - Kind: application
        - Path: src/notes
        - Depends on: none
        """})
    S("check", "describe-parts", "design")
    S("phase", "describe-parts", "accredit", show=False)
    review("describe-parts")
    decide("describe-parts", "design")
    lite_retro("describe-parts", "the folder of the notes API")
    S("archive", "describe-parts")
    commit("archive describe-parts")
    S("design", "--lint")
    S("design", "--map")

    # ---------------------------------------------------------------- 2. m1: extract-notes-core
    mark("extract-notes-core design")
    S("new", "extract-notes-core", "--track", "lite")
    fill("extract-notes-core", "Move note storage into a library that the API imports. Search and the admin tool will too.",
         "every part reads and writes notes the same way.",
         "`notes_core.NoteStore` keeps notes per owner, and `notes-api` imports it.",
         "Unit tests in `libs/notes-core/tests`, run by the library's own gate.",
         {"libs/notes-core/notes_core/__init__.py": "C", "libs/notes-core/tests/test_store.py": "C", "src/notes/notes.py": "C"},
         """
        ## Page: index.md

        ## Not covered yet

        ### Notes
        Change: removed

        Reason: the page notes-core/notes/storage.md describes them

        Migration: none

        ## Page: notes-core/index.md

        ## Component

        ### Component: notes-core
        Change: added

        - Kind: library
        - Path: libs/notes-core
        - Depends on: none
        - Contracts:
          - api: `libs/notes-core/notes_core/__init__.py`

        ## Page: notes-api/index.md

        ## Component

        ### Component: notes-api
        Change: modified

        - Kind: application
        - Path: src/notes
        - Depends on: notes-core

        ## Page: notes-core/notes/storage.md

        ## Overview

        ### Purpose
        Change: added

        Keeps each user's notes, so every part of Acme Notes reads and writes them the same way.

        ## Requirements

        ### Requirement: [NOTE-01] Notes belong to their owner
        Change: added

        The system SHALL return a user's notes only to that user.

        #### Scenario: [NOTE-01.1] Another user's notes stay hidden
        - **GIVEN** Alex has saved a note
        - **WHEN** Dana lists her notes
        - **THEN** Alex's note is not among them

        ## Interfaces

        ### NoteStore
        Change: added

        `add(owner, text)` saves a note. `list(owner) -> list` returns that owner's notes, oldest first.
        """, impact="The API in `src/notes/` reads notes through the library. Sessions stay as they are.\n\n"
         "### Must keep working\n\n- SESS-01.1: sign-in returns a token")
    own_gates("notes-core", TEST)
    S("design", "--map", "--change", "extract-notes-core")
    S("check", "extract-notes-core", "design")
    S("status", "extract-notes-core")

    mark("out of order")
    S("new", "search-service", "--track", "lite")
    S("roadmap")

    mark("extract-notes-core sprint")
    reviewed("extract-notes-core")
    plan("extract-notes-core", """
        # Backlog: extract-notes-core

        > **TL;DR** One story: the note store becomes a library the API uses.

        #### S1 - As a developer, I want one note store, so that every part reads notes the same way
        - **Covers**: NOTE-01.1
        - **Design**: Build
        - **Points**: 2
        - **Priority**: Must
        - **Depends**: none
        - **Type**: story
        - [ ] T1.1 Write a failing test for NOTE-01.1 - files: libs/notes-core/tests/test_store.py - needs: none
        - [ ] T1.2 Implement NoteStore - files: libs/notes-core/notes_core/__init__.py - needs: T1.1
        - [ ] T1.3 Use NoteStore in the API - files: src/notes/notes.py - needs: T1.2

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Notes live in notes-core | S1 | 2 |
        """)
    sprint("extract-notes-core", {
        "libs/notes-core/notes_core/__init__.py": '''
            """notes-core: the note store every part of Acme Notes shares."""


            class NoteStore:
                def __init__(self) -> None:
                    self._notes: dict = {}

                def add(self, owner: str, text: str) -> None:
                    self._notes.setdefault(owner, []).append(text)

                def list(self, owner: str) -> list:
                    return list(self._notes.get(owner, []))
            ''',
        "libs/notes-core/tests/test_store.py": '''
            import sys
            import unittest
            from pathlib import Path

            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from notes_core import NoteStore  # noqa: E402


            class NoteStoreTest(unittest.TestCase):
                def test_other_users_notes_stay_hidden__NOTE_01_1(self) -> None:
                    store = NoteStore()
                    store.add("alex", "buy milk")
                    self.assertEqual(store.list("dana"), [])
            ''',
        "src/notes/notes.py": '''
            """The API's note endpoints read and write through notes-core."""
            from notes_core import NoteStore

            store = NoteStore()
            '''}, show_gates=True)
    S("impact", "extract-notes-core")
    mark("extract-notes-core archive")
    finish("extract-notes-core", show_archive=True)
    S("roadmap")

    # ---------------------------------------------------------------- 3. m2: search-contracts (a contract library)
    mark("search-contracts")
    S("new", "search-contracts", "--track", "lite", show=False)
    fill("search-contracts", "The search API is defined once, in `proto/`, and code for each language is generated from it.",
         "callers in any language share one definition.",
         "`proto/` holds the `.proto` files and `buf.yaml`. It has no behaviour of its own: it is a contract library.",
         "`buf lint` and `buf breaking` run as the component's gates.",
         {"proto/buf.yaml": "C", "proto/acme/search/v1/search.proto": "C"}, """
        - Interfaces: N/A: the file is the interface, and the service's page will describe it

        ## Page: search-proto/index.md

        ## Component

        ### Component: search-proto
        Change: added

        - Kind: library
        - Path: proto
        - Depends on: none
        - Contracts:
          - search: `proto/acme/search/v1/search.proto`
        """, skip_specs=True)
    own_gates("search-proto", "- lint: `buf lint`", "- breaking: `buf breaking --against '../.git#branch=main,subdir=proto'`")
    S("design", "--map", "--change", "search-contracts")
    reviewed("search-contracts")
    plan("search-contracts", """
        # Backlog: search-contracts

        > **TL;DR** One enabler: the search API definition.

        #### S1 - Define the search API
        - **Design**: Build
        - **Points**: 1
        - **Priority**: Must
        - **Depends**: none
        - **Type**: enabler
        - [ ] T1.1 Write search.proto and buf.yaml - files: proto/buf.yaml, proto/acme/search/v1/search.proto - needs: none

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | The search API is defined | S1 | 1 |
        """)
    sprint("search-contracts", {
        "proto/buf.yaml": "version: v2\n",
        "proto/acme/search/v1/search.proto": '''
            syntax = "proto3";
            package acme.search.v1;

            message SearchRequest { string owner = 1; string text = 2; }
            message SearchResponse { repeated string note_ids = 1; }

            service SearchService { rpc Search(SearchRequest) returns (SearchResponse); }
            '''})
    finish("search-contracts")

    # ---------------------------------------------------------------- 4. m2: search-service
    mark("search-service")
    fill("search-service", "A small service that answers the search API from notes-core.", "users find their notes by text.",
         "`apps/search` imports notes-core for storage and the code generated from `proto/` for its API.",
         "Unit tests in `apps/search/tests`.",
         {"apps/search/search.py": "C", "apps/search/openapi.yaml": "C", "apps/search/tests/test_search.py": "C"}, """
        ## Page: search-service/index.md

        ## Component

        ### Component: search-service
        Change: added

        - Kind: application
        - Path: apps/search
        - Depends on: notes-core, search-proto
        - Contracts:
          - http: `apps/search/openapi.yaml`

        ## Page: search-service/notes/search.md

        ## Overview

        ### Purpose
        Change: added

        Lets a user find their own notes by the words in them.

        ## Requirements

        ### Requirement: [SRCH-01] Search finds a user's own notes
        Change: added

        The system SHALL return the user's notes that contain every search word, and no one else's.

        #### Scenario: [SRCH-01.1] Matching note is found
        - **GIVEN** Alex has a note "buy milk"
        - **WHEN** Alex searches for "milk"
        - **THEN** that note is returned

        ## Interfaces

        ### Search API
        Change: added

        `SearchService.Search` in `proto/acme/search/v1/search.proto`: the owner and the text go in, a list of
        notes comes out.

        ## Page: index.md

        ## Structure

        ### One process
        Change: removed

        Reason: search runs as a second process.
        Migration: none

        ### Two processes
        Change: added

        Two processes behind the company's reverse proxy: the notes API (`src/notes/`, sessions) and the search
        service (`apps/search/`). An HTTP layer in front of the session store turns its errors into responses.
        """, impact="One new part; the notes API stays as it is. `docs/design/index.md` spoke of one process.\n\n### Must keep working\n\n"
                "- SESS-01.1: sign-in returns a token")
    own_gates("search-service", TEST)
    S("check", "search-service", "design")
    reviewed("search-service")
    plan("search-service", """
        # Backlog: search-service

        > **TL;DR** One story: search by text.

        #### S1 - As a user, I want to search my notes, so that I find them quickly
        - **Covers**: SRCH-01.1
        - **Design**: Build
        - **Points**: 3
        - **Priority**: Must
        - **Depends**: none
        - **Type**: story
        - [ ] T1.1 Write a failing test for SRCH-01.1 - files: apps/search/tests/test_search.py - needs: none
        - [ ] T1.2 Implement search - files: apps/search/search.py, apps/search/openapi.yaml - needs: T1.1

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Users can search | S1 | 3 |
        """)
    sprint("search-service", {
        "apps/search/openapi.yaml": "openapi: 3.0.0\n",
        "apps/search/search.py": '''
            """Search a user's notes by text."""


            def search(notes: list, text: str) -> list:
                words = text.lower().split()
                return [n for n in notes if all(w in n.lower() for w in words)]
            ''',
        "apps/search/tests/test_search.py": '''
            import sys
            import unittest
            from pathlib import Path

            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from search import search  # noqa: E402


            class SearchTest(unittest.TestCase):
                def test_matching_note_is_found__SRCH_01_1(self) -> None:
                    self.assertEqual(search(["buy milk", "call Dana"], "milk"), ["buy milk"])
            '''})
    finish("search-service")
    S("design", "--map")

    # ---------------------------------------------------------------- 5. m2: a breaking contract change
    mark("search-paging")
    S("new", "search-paging", "--track", "full", "--appetite", "1")
    roadmap = R.w / "docs/design/roadmap.md"
    after = re.search(r"\| search-contracts .*\n", roadmap.read_text())[0]
    roadmap.write_text(roadmap.read_text().replace(after, after + "| search-paging | Answers of a bounded size | Must | search-service "
                                                   "| It changes that service's API | High | 1 |\n"))
    S("set", "search-paging", "skip_specs", "true", show=False)
    paging = PAGING | {8: """
        - Structure: N/A: no part moves
        - Data: N/A: notes are stored as before
        - Flows and errors: N/A: an unknown page token gives an empty page
        - Cross-cutting: N/A: nothing new
        - Technology and deployment: N/A: both parts ship together, as always

        ## Page: search-service/notes/search.md

        ## Interfaces

        ### Search API
        Change: modified

        `SearchService.Search` in `proto/acme/search/v1/search.proto`: the owner, the text and a page token go in.
        At most 50 `hits` come out, with `next_page` when there are more.
        """}
    ideate_first("search-paging", paging)
    backlog_paging = """
        # Backlog: search-paging

        > **TL;DR** Change the search API{extra_tldr}.

        #### S1 - Page search results
        - **Design**: Build, D1, search-service/notes/search#Search API, search-proto/search
        - **Points**: 3
        - **Priority**: Must
        - **Depends**: none
        - **Type**: enabler
        - [ ] T1.1 Add paging to search.proto - files: proto/acme/search/v1/search.proto - needs: none
        {extra_task}
        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Search pages its results | S1 | 3 |
        """
    plan("search-paging", backlog_paging.replace("{extra_tldr}", "").replace("{extra_task}", ""))
    S("check", "search-paging", "backlog", ok=False)
    declared = textwrap.dedent(paging[7]) + "\n### Contracts\n\n- search-proto/search: breaking"
    record("search-paging", paging | {7: declared})
    S("check", "search-paging", "design", ok=False)
    record("search-paging", paging | {6: PAGING_DECISION, 7: declared + " (D1)", 8: textwrap.dedent(paging[8]) + textwrap.dedent("""
        ## Page: index.md

        ## Key decisions

        ### Search answers in pages
        Change: added

        One API that returns at most 50 hits at a time, because large accounts have thousands (search-paging/D1).

        Applies to: search-proto, search-service
        """)})
    S("check", "search-paging", "design")
    S("check", "search-paging", "backlog", ok=False)
    plan("search-paging", backlog_paging.replace("{extra_tldr}", " and its one caller")
         .replace("{extra_task}", "- [ ] T1.2 Read paged results in search-service - files: apps/search/search.py - needs: T1.1\n"))
    S("check", "search-paging", "backlog")
    S("impact", "search-paging")
    reviewed("search-paging")
    decide("search-paging", "design", show=True)
    S("phase", "search-paging", "sprint", show=False)
    sprint("search-paging", {
        "proto/acme/search/v1/search.proto": '''
            syntax = "proto3";
            package acme.search.v1;

            message SearchRequest { string owner = 1; string text = 2; string page = 3; }
            message SearchResponse { repeated string hits = 1; string next_page = 2; }

            service SearchService { rpc Search(SearchRequest) returns (SearchResponse); }
            ''',
        "apps/search/search.py": '''
            """Search a user's notes by text, a page at a time."""


            def search(notes: list, text: str, size: int = 50) -> list:
                words = text.lower().split()
                return [n for n in notes if all(w in n.lower() for w in words)][:size]
            '''}, show_gates=True, agreed=False)
    finish("search-paging", full=True)

    # ---------------------------------------------------------------- 6. m2: reindex-tool, completing the milestone
    mark("reindex-tool")
    S("new", "reindex-tool", "--track", "lite", show=False)
    fill("reindex-tool", "An operator tool that rebuilds the search index after a restore.", "operators can rebuild the index.",
         "`tools/reindex` calls the search service's HTTP API.", "A unit test for the batching logic.",
         {"tools/reindex/reindex.py": "C", "tools/reindex/tests/test_reindex.py": "C"}, """
        - Interfaces: N/A: it uses search-service/http as it is

        ## Page: reindex/index.md

        ## Component

        ### Component: reindex
        Change: added

        - Kind: tool
        - Path: tools/reindex
        - Supports: search-service
        - Uses: search-service/http
        """, skip_specs=True)
    own_gates("reindex", TEST)
    reviewed("reindex-tool")
    plan("reindex-tool", """
        # Backlog: reindex-tool

        > **TL;DR** One chore: the reindex tool.

        #### S1 - Rebuild the search index
        - **Design**: Build
        - **Points**: 1
        - **Priority**: Should
        - **Depends**: none
        - **Type**: chore
        - [ ] T1.1 Write the tool and its test - files: tools/reindex/reindex.py, tools/reindex/tests/test_reindex.py - needs: none

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Operators can reindex | S1 | 1 |
        """)
    sprint("reindex-tool", {
        "tools/reindex/reindex.py": '''
            """Rebuild the search index in batches."""


            def batches(ids: list, size: int = 100) -> list:
                return [ids[i:i + size] for i in range(0, len(ids), size)]
            ''',
        "tools/reindex/tests/test_reindex.py": '''
            import sys
            import unittest
            from pathlib import Path

            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from reindex import batches  # noqa: E402


            class BatchTest(unittest.TestCase):
                def test_batches(self) -> None:
                    self.assertEqual(batches([1, 2, 3], 2), [[1, 2], [3]])
            '''})
    finish("reindex-tool", show_archive=True)
    S("roadmap")
    S("design", "--map")
    S("design", "--lint")
    S("doctor")
    return "\n".join(R.log)


def replay_tracks(work: Path) -> str:
    """docs/walkthrough-lite.md: one Monday's requests, triaged as skip, lite and full."""
    start(work)

    # ---------------------------------------------------------------- 1. skip: a README fix
    mark("skip")
    S("status")
    readme = R.w / "README.md"
    readme.write_text(readme.read_text() + "\nRun the example's tests:\n\n```bash\n"
                      "PYTHONPATH=src python3 -m pytest tests\n```\n")
    commit("docs: say how to run the example's tests")

    # ---------------------------------------------------------------- 2. lite: rename an error reason
    mark("lite")
    S("design", "SESS-02")
    S("new", "idle-reason-code", "--track", "lite")
    c = "specmaker/changes/idle-reason-code/"
    page = (R.w / "docs/design/notes-api/identity/session.md").read_text()
    req = page[page.index("### Requirement: [SESS-02]"):page.index("### Requirement: [SESS-03]")].split("Last changed by")[0].strip()
    title, body = req.split("\n", 1)
    renamed = (f"{title}\nChange: modified\n" + body).replace("reason `session_expired`", "reason `session_idle_timeout`")
    reason = {"tldr": "An idle session is rejected with `session_idle_timeout` instead of `session_expired`.",
              "goal": "clients can tell an idle session from one that is 12 hours old.",
              "approach": '`SessionStore.validate` raises `SessionExpired("session_idle_timeout")`. Nothing else changes.',
              "tests": "The existing SESS-02.3 test asserts the new reason.",
              "files": {"src/notes/session.py": "M", "tests/test_session.py": "M"},
              "impact": "Changes SESS-02 in `src/notes/session.py` and `tests/test_session.py`. The mobile app is the only client that reads the reason, "
                        "and ships the new value in the same release.\n\n### Must keep working\n\n- SESS-03.1: a session still ends after 12 hours"}
    requirement = f"## Page: notes-api/identity/session.md\n\n## Requirements\n\n{renamed}\n"
    fill("idle-reason-code", **reason, changes="- Structure: N/A: no part moves\n\n" + requirement)
    S("check", "idle-reason-code", "design", ok=False)
    fill("idle-reason-code", **reason, changes="- Structure: N/A: no part moves\n\n" + requirement + textwrap.dedent("""
        ## Interfaces

        ### SessionStore
        Change: modified

        """) + block(page, "SessionStore").replace("`session_expired`", "`session_idle_timeout`") + textwrap.dedent("""
        ## Flows and errors

        ### Validating a token
        Change: modified

        """) + block(page, "Validating a token").replace("`session_expired`", "`session_idle_timeout`"))
    S("check", "idle-reason-code", "design")
    S("phase", "idle-reason-code", "accredit", show=False)
    review("idle-reason-code", show=True)
    S("phase", "idle-reason-code", "scrum", show=False)
    backlog = """
        # Backlog: idle-reason-code

        > **TL;DR** One story, one sprint.

        #### S1 - As the mobile app, I want a distinct idle reason, so that I can explain why the user was signed out
        - **Covers**: {covers}
        - **Design**: Build
        - **Points**: 1
        - **Priority**: Must
        - **Depends**: none
        - **Type**: story
        - [ ] T1.1 Assert the new reason in the SESS-02.3 test - files: tests/test_session.py - needs: none
        - [ ] T1.2 Raise the new reason - files: src/notes/session.py - needs: T1.1

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Idle sessions report their own reason | S1 | 1 |
        """
    write(c + "backlog.md", backlog.replace("{covers}", "SESS-02.3"))
    S("check", "idle-reason-code", "backlog", ok=False)
    write(c + "backlog.md", backlog.replace("{covers}", "SESS-02.1, SESS-02.2, SESS-02.3"))
    S("check", "idle-reason-code", "backlog")
    S("phase", "idle-reason-code", "sprint", "--agreed", "Yes, both look right. Build it.")
    commit("idle-reason-code: design and plan")

    # ---------------------------------------------------------------- 3. a skip while a change is in flight
    mark("skip in flight")
    clock = R.w / "src/notes/clock.py"
    clock.write_text(clock.read_text() + "\n# The clock is injected so tests can move time (idle-session-timeout/D2).\n")
    commit("clock: say why the clock is injected")
    S("sprint-start", "idle-reason-code", "1", ok=False)
    S("sprint-start", "idle-reason-code", "1", "--accept", "early-code:all", "a comment in clock.py, no change of behaviour")

    # ---------------------------------------------------------------- the lite sprint and archive
    session = R.w / "src/notes/session.py"
    session.write_text(session.read_text().replace('raise SessionExpired("session_expired")',
                                                   'raise SessionExpired("session_idle_timeout")'))
    tests = R.w / "tests/test_session.py"
    tests.write_text(tests.read_text().replace('"session_expired"', '"session_idle_timeout"'))
    built("idle-reason-code", 1, "Idle sessions report their own reason.", "Run `python3 -m unittest`: the idle test asks for `session_idle_timeout`.", show=True)
    commit("idle-reason-code: sprint 1")
    verify("idle-reason-code", 1, show=True)
    decide("idle-reason-code", "sprint", "1", show=True)
    lite_retro("idle-reason-code", "the reason `session_idle_timeout`", "a one-line code change was still a change of the design")
    S("archive", "idle-reason-code")
    commit("archive idle-reason-code")

    # ---------------------------------------------------------------- 4. full: share notes
    mark("full")
    S("new", "share-notes", "--track", "full")
    S("status", "share-notes")
    S("check", "share-notes", "record", ok=False)
    write("specmaker/changes/share-notes/backlog.md", """
        # Backlog: share-notes

        > **TL;DR** Draft.

        #### S1 - As a user, I want to share a note, so that a teammate can read it
        - **Design**: Build
        - **Size**: XL
        - **Priority**: Must
        - **Depends**: none
        - **Type**: enabler
        - [ ] T1.1 Add a share table - files: src/notes/sharing.py - needs: none

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Notes can be shared | S1 | 8 |
        """)
    S("check", "share-notes", "backlog", ok=False)

    # ---------------------------------------------------------------- 5. the wrong track
    mark("wrong track")
    S("new", "note-templates", "--track", "lite")
    S("set", "note-templates", "track", "full")
    S("status", "note-templates")
    return "\n".join(R.log)


# ==================================================================== walkthrough 4: unknowns, probes and spikes
SHARE_WHY = """
    > **TL;DR** A note's owner creates a read-only link that a teammate opens
    > without signing in, and can revoke it. Four unknowns; one needs real phones.

    ### Problem
    Users paste note text into chat to share it. Copies go stale and cannot be withdrawn.

    ### Users
    Note owners; teammates who read; Dana (product); Priya (mobile).

    ### Goals
    - G1: a teammate reads a shared note from a link, on web and mobile.
    - G2: the owner can withdraw a link at any time.

    ### Non-goals
    - NG1: no editing through a link; read-only.
    - NG2: no sharing outside the workspace.

    ### Success measures
    | Measure | Baseline | Target | How measured |
    |---|---|---|---|
    | Notes pasted into chat | 40 a week | under 10 a week | support survey after a month |

    ### Constraints and assumptions
    The mobile apps open links in their in-app browser and cannot ship a release this month.
    """

SHARE_CHALLENGE = """
    | Requirement | Goal | Without it | Simpler or existing option checked | Outcome |
    |---|---|---|---|---|
    | G1, a link | G1 | people go on pasting copies | invite the teammate to the note: it needs accounts per note | Kept |
    | G2, withdraw | G2 | a leaked link works forever | a link that expires | Kept: Dana wants it withdrawn at once |
    | SHARE-01, open by link | G1 | people go on pasting copies | invite the teammate to the note | Kept |
    | SHARE-02, revoke | G2 | a leaked link works forever | a link that expires | Kept: Dana wants it withdrawn at once |

    Contradictions: none
    """

SHARE_UNKNOWNS = """
    ### Unknowns

    | ID | Unknown | Affects | Class | Answer, assumption or tripwire |
    |---|---|---|---|---|
    | U1 | Can a share link reuse the session token machinery? | {u1} |
    | U2 | Does signing out end all of a user's sessions, or one? | {u2} |
    | U3 | Does the token survive the mobile apps' in-app browser? | {u3} |
    | U4 | Do teammates share links only inside the workspace? | {u4} |

    ### Risks

    | Risk | Likelihood | Impact | Mitigation | Owner |
    |---|---|---|---|---|
    | A link leaks into a public channel | medium | medium | revoke per link | Dana |
    """
OPEN = {"u1": "G1 | resolve | ", "u2": "G2 | probe | ", "u3": "G1 | spike | ", "u4": "NG2 | assume | "}
SETTLED = {
    "u1": "D1 | resolve | No: `SessionStore.validate` returns a user id and refreshes the idle timer (src/notes/session.py), so "
          "a link would sign the reader in. L-002",
    "u2": "SHARE-02 | probe | One: `sign_out` ends only the token given, so revoking a link cannot ride on sign-out "
          "(probes/U2-sign-out-scope.md)",
    "u3": "SHARE-01 | spike | spike-link-token: a path segment survives on iOS and Android",
    "u4": "NG2 | assume | Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches"}

SHARE_IDEATE = {
    1: SHARE_WHY,
    2: "None of the existing pages or files change; `docs/design/index.md` gets one more key decision. A link never signs anyone in, so "
       "sessions stay as they are.\n\n"
       "| Component | Implementation | Because | Outcome | What, or why not |\n|---|---|---|---|---|\n"
       "| notes-api | . | it gets share links: section 8 changes its design, and 'Share links are not sessions' applies to it | rework | in this change, a new module |",
    3: SHARE_CHALLENGE,
    4: SHARE_UNKNOWNS.format(**OPEN),
    5: """
    ### Solution
    A share link carries a random token. Opening it shows the note read-only. Revoking deletes the token.

    ### Alternatives
    - Invite the teammate to the note: needs accounts and permissions per note, a much larger change.
    - Do nothing: copies in chat go on.

    ### Settled for propose
    Read-only links (L-001).
    """}

SHARE_DESIGN = {
    4: SHARE_UNKNOWNS.format(**SETTLED),
    6: """
    ### D1: Share links are their own tokens, not sessions

    - Why: a link must never sign anyone in (U1).
    - Decided by: Alex
    - Consequences: a second token store to keep in memory.
    - Supersedes: none
    - Costly to reverse: yes

    #### Option 1: reuse the tokens of SessionStore
    `validate()` returns a user and refreshes the idle timer.

    #### Option 2: a separate ShareLinks store
    A link grants one note and nothing else.

    New dependencies or services: none

    Touches login, secrets, personal data or payments: yes. A link opens a note without signing in.
    """,
    7: """
    ### Test strategy
    Unit tests in `tests/test_sharing.py`, named with scenario IDs.

    ### Migration and rollout
    N/A: a new module with no stored data.

    ### Phases
    | Phase | Delivers | Scenarios | Exit check |
    |---|---|---|---|
    | P1 | Links open and revoke | SHARE-01.1, SHARE-01.2, SHARE-02.1 | tests pass |

    ### File boundary
    | Path | C/M/D | Phase | Note |
    |---|---|---|---|
    | `src/notes/sharing.py` | C | P1 | |
    | `tests/test_sharing.py` | C | P1 | |
    """,
    8: """
    - Structure: N/A: one more module in the same process
    - Cross-cutting: N/A: errors carry a reason code, as elsewhere
    - Technology and deployment: N/A: standard library only, no configuration keys

    ## Page: index.md

    ## Key decisions

    ### Share links are not sessions
    Change: added

    A link has its own token and store, because it must never sign anyone in (share-notes/D1).

    ## Page: notes-api/notes/sharing.md

    ## Overview

    ### Purpose
    Change: added

    Lets a note's owner give a teammate read-only access through a link, and withdraw it.

    ## Requirements

    ### Requirement: [SHARE-01] Open a shared note
    Change: added

    The system SHALL let anyone holding a valid share link read the linked note without signing in.

    #### Scenario: [SHARE-01.1] A valid link opens the note
    - **GIVEN** a link created for note n1
    - **WHEN** the link is opened
    - **THEN** note n1 is returned read-only

    #### Scenario: [SHARE-01.2] An unknown link is refused
    - **WHEN** a link that was never created is opened
    - **THEN** it is refused with `share_not_found`

    ### Requirement: [SHARE-02] Revoke a link
    Change: added

    The system SHALL refuse a link after its owner revokes it.

    #### Scenario: [SHARE-02.1] A revoked link is refused
    - **GIVEN** a revoked link
    - **WHEN** it is opened
    - **THEN** it is refused with `share_revoked`

    ## Data

    ### Share link
    Change: added

    In memory: token (str) to note ID (str). Tokens come from `secrets.token_urlsafe(24)`. They never appear in logs.

    ## Interfaces

    ### ShareLinks
    Change: added

    `create(note_id) -> token`, `open(token) -> note_id`, `revoke(token)`, in `src/notes/sharing.py`.
    Link format: `https://notes.acme.test/s/<token>`, with the token as a path segment.

    ## Flows and errors

    ### Opening a link
    Change: added

    An unknown token raises `ShareNotFound("share_not_found")`; a revoked one raises `ShareNotFound("share_revoked")`.
    """}

SHARE_BACKLOG = """
    # Backlog: share-notes

    > **TL;DR** Two stories, one sprint.

    #### S1 - As a teammate, I want to open a shared note, so that I can read it without an account
    - **Covers**: SHARE-01.1, SHARE-01.2
    - **Design**: Build, D1, notes-api/notes/sharing#Share link, notes-api/notes/sharing#ShareLinks, notes-api/notes/sharing#Opening a link
    - **Points**: 3
    - **Priority**: Must
    - **Depends**: none
    - [ ] T1.1 Write failing tests for SHARE-01.1, SHARE-01.2 - files: tests/test_sharing.py - needs: none
    - [ ] T1.2 Create and open links - files: src/notes/sharing.py - needs: T1.1

    #### S2 - As an owner, I want to revoke a link, so that a leaked link stops working
    - **Covers**: SHARE-02.1
    - **Design**: Build
    - **Points**: 2
    - **Priority**: Must
    {depends}- [ ] T2.1 Write failing tests for SHARE-02.1 - files: tests/test_sharing.py - needs: none
    - [ ] T2.2 Revoke links - files: src/notes/sharing.py - needs: T2.1

    ## Sprint Plan

    | Sprint | Goal | Stories | Points |
    |---|---|---|---|
    | 1 | Links open and revoke | S1, S2 | 5 |
    """

SPIKE_ROADMAP = """
    # Roadmap

    ## Milestone: m1-sharing
    - Goal: a note is shared without copying it.

    | Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
    |---|---|---|---|---|---|---|
    | spike-link-token | Spike: does the token survive the in-app browsers? | Must | none | | High | 1 |
    | share-notes | Read-only links to a note | Must | spike-link-token | The form of the link depends on the answer | Medium | 1 |
    """

SPIKE_RECORD = """
    ## 1. Why

    > **TL;DR** Two hours with two phones decide what a share link looks like.

    ### Question

    Does a token in the path of a link reach our server unchanged from the in-app browsers of the iOS and Android apps? Neither
    vendor documents it, and U3 of share-notes waits for it.

    ## 2. Impact

    None: no code changes. The design of share-notes depends on the answer.

    ## 3. Challenge

    | Requirement | Goal | Without it | Simpler or existing option checked | Outcome |
    |---|---|---|---|---|
    | The question | Links that open on phones | The design rests on a guess | The vendors' documentation: it says nothing about paths | Kept |

    Contradictions: none

    ## 4. Unknowns and risks

    None: the question is the only one.

    ## Experiment

    ### What is tried

    Priya opens `https://notes.acme.test/s/<token>` in both apps. The test server logs what arrives.

    ### Limit

    - Hours: 2
    - Money: 0

    ### Version

    iOS app 5.2, Android app 5.2.

    ### Results

    | Result | What it means | Changes in the roadmap |
    |---|---|---|
    | survives | The token stays a path segment | none |
    | changed | The link carries it as a query parameter | share-notes |

    ## Answer

    Result:
    """

SHARE_CODE = '''"""Share links for notes (notes/sharing: SHARE-01, SHARE-02). Separate from sessions: share-notes/D1."""

import secrets
from typing import Dict, Set


class ShareNotFound(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ShareLinks:
    def __init__(self) -> None:
        self._links: Dict[str, str] = {}
        self._revoked: Set[str] = set()

    def create(self, note_id: str) -> str:
        token = secrets.token_hex(24)   # lower-case: the web router lower-cases paths (U5, CR-001)
        self._links[token] = note_id
        return token

    def open(self, token: str) -> str:
        if token in self._revoked:
            raise ShareNotFound("share_revoked")
        if token not in self._links:
            raise ShareNotFound("share_not_found")
        return self._links[token]

    def revoke(self, token: str) -> None:
        if self._links.pop(token, None) is not None:
            self._revoked.add(token)
'''

SHARE_TESTS = '''"""Tests name the scenario IDs they prove."""

import unittest

from notes.sharing import ShareLinks, ShareNotFound


class SharingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.links = ShareLinks()

    def test_valid_link_opens_note__SHARE_01_1(self) -> None:
        self.assertEqual(self.links.open(self.links.create("n1")), "n1")

    def test_unknown_link_refused__SHARE_01_2(self) -> None:
        with self.assertRaises(ShareNotFound) as e:
            self.links.open("nope")
        self.assertEqual(e.exception.reason, "share_not_found")

    def test_revoked_link_refused__SHARE_02_1(self) -> None:
        token = self.links.create("n1")
        self.links.revoke(token)
        with self.assertRaises(ShareNotFound) as e:
            self.links.open(token)
        self.assertEqual(e.exception.reason, "share_revoked")

    def test_tokens_survive_a_lower_casing_router(self) -> None:
        token = self.links.create("n1")
        self.assertEqual(self.links.open(token.lower()), "n1")
'''

PROBE = '''"""Probe U2: does sign_out end every session of a user, or only the token given? Throwaway code."""
from notes.session import SessionExpired, SessionStore

store = SessionStore()
first, second = store.create("u1"), store.create("u1")
store.sign_out(first)
for name, token in (("first", first), ("second", second)):
    try:
        print(name, "token after sign_out:", "valid for", store.validate(token))
    except SessionExpired as e:
        print(name, "token after sign_out:", e.reason)
'''


def replay_unknowns(work: Path) -> str:
    """docs/walkthrough-full.md: the full-track 'share notes' change, with unknowns settled before the lock."""
    start(work, "- SHARE: notes-api/notes/sharing\n")
    cid, c = "share-notes", "specmaker/changes/share-notes/"

    # ---------------------------------------------------------------- 1. ideate: the register starts in section 4
    mark("ideate")
    S("new", cid, "--track", "full")
    S("ledger", cid, "--kind", "decision", "Links are read-only; editing through a link is out of scope.", show=False)
    record(cid, SHARE_IDEATE)
    S("check", cid, "record")
    review(cid, show=True)
    S("phase", cid, "propose", show=False)

    # ---------------------------------------------------------------- 2. propose: resolve, probe, then design
    mark("propose")
    S("ledger", cid, "--kind", "answer", "U1: SessionStore.validate returns a user id and refreshes the idle "
      "timer, so a share link cannot reuse it.", show=False)
    record(cid, SHARE_IDEATE | SHARE_DESIGN)
    S("check", cid, "design", ok=False)
    write(c + "probes/U2/probe.py", PROBE)
    out = sh(f"PYTHONPATH=src python3 {c}probes/U2/probe.py")
    expected = "first token after sign_out: session_invalid\nsecond token after sign_out: valid for u1\n"
    if out != expected:
        raise RuntimeError(f"probe U2 output changed:\n{out}")
    R.log.append(f"$ PYTHONPATH=src python3 {c}probes/U2/probe.py\n{out}")
    write(c + "probes/U2-sign-out-scope.md", """
        # Probe U2: does signing out end all of a user's sessions?

        - Unknown: U2 in section 4 of the record
        - Time box: 20 minutes

        ## Method
        Read `SessionStore.sign_out`, then ran `probes/U2/probe.py`: two sessions for one user, sign out one.

        ## Findings
        The first token is refused with `session_invalid`; the second is still valid for `u1`.

        ## Answer
        Signing out ends only the token given. Revoking a share link cannot rely on sign-out.

        ## Effect on the Design
        SHARE-02 revokes per link, and `ShareLinks.revoke` stores no user.
        """)
    S("check", cid, "design", ok=False)

    # ---------------------------------------------------------------- 3. the spike: a small change of its own
    mark("spike")
    spike, sc = "spike-link-token", "specmaker/changes/spike-link-token/"
    S("new", spike, "--kind", "spike", "--title", "Spike: does the token survive the in-app browsers?")
    write("docs/design/roadmap.md", SPIKE_ROADMAP)
    f = R.w / f"docs/design/decisions/{spike}.md"
    head, body = f.read_text().split("## 1.")[0], textwrap.dedent(SPIKE_RECORD).lstrip("\n")
    f.write_text(head + body.replace(re.search(r"> .*\n\n", body)[0], "").split("## 3.")[0])
    S("impact", spike, "--confirm", "Right, only the question.", show=False)
    f.write_text(head + body)
    S("phase", spike, "accredit", show=False)
    review(spike)
    S("phase", spike, "scrum")
    S("phase", spike, "sprint", "--agreed", "Yes, two hours with Priya's phones.")
    commit(f"{spike}: agreed")
    S("sprint-start", spike, "1")
    write(sc + "experiment/server-log.txt", """
        2026-12-14T10:02:11 iOS     GET /s/q3Zp-Token_1
        2026-12-14T10:03:40 Android GET /s/q3Zp-Token_1
        """)
    f.write_text(f.read_text().split("Result:\n")[0] + textwrap.dedent("""
        Result: survives

        Both apps delivered the full path (experiment/server-log.txt). Android dropped a `#fragment`, so a link must not use one.
        To repeat it, open any `/s/<token>` link in both apps and read the log of the test server.
        """).lstrip("\n"))
    built(spike, 1, "The question is answered: the token survives.", "Open a `/s/<token>` link in both apps, and read the log.")
    commit(f"{spike}: answer")
    verify(spike, 1)
    decide(spike, "sprint", "1", show=True)
    lite_retro(spike, "the answer, in two hours as planned")
    S("archive", spike)
    commit(f"archive {spike}")

    # ---------------------------------------------------------------- 4. review, plan, and one decision for both
    mark("review and plan")
    S("check", cid, "design")
    S("phase", cid, "accredit", show=False)
    review(cid, show=True)
    S("phase", cid, "scrum")
    write(c + "backlog.md", SHARE_BACKLOG.replace("{depends}", ""))
    S("check", cid, "backlog", ok=False)
    write(c + "backlog.md", SHARE_BACKLOG.replace("{depends}", "- **Depends**: S1\n    "))
    S("check", cid, "backlog")
    decide(cid, "design", show=True)
    S("status", cid)
    S("phase", cid, "sprint")
    commit("share-notes: phase sprint")

    # ---------------------------------------------------------------- 5. an unknown nobody listed
    mark("escaped")
    S("sprint-start", cid, "1")
    S("ledger", cid, "--kind", "escaped", "The web router lower-cases URL paths (Kim, web team), so the mixed-case "
      "tokens of token_urlsafe break on the web. Not in the register; affects SHARE-01 and the block Share link.")
    S("cr", "add", cid, "--title", "Share tokens must survive a lower-casing router", "--by", "Kim",
      "--reason", "The web router lower-cases paths; the design fixes token_urlsafe.", "--blocker")
    S("impact", cid, show=False)
    decide(cid, "request", "CR-001", "--outcome", "amend", "--reason", "Wrong token alphabet in the design; no code yet.", show=True)
    S("amend", cid, "--cr", "CR-001", "--to", "propose", "--reason", "token alphabet (escaped unknown, CR-001)")
    settled = SHARE_DESIGN[4].replace(
        "\n\n    ### Risks", "\n    | U5 | Does every client keep the token's letter case? | SHARE-01 | resolve | No: the web router "
        "lower-cases paths (CR-001); tokens are lower-case hex. Source: Kim, web team |\n\n    ### Risks")
    hexed = SHARE_DESIGN[8].replace("Tokens come from `secrets.token_urlsafe(24)`.",
                                    "Tokens are lower-case hex from `secrets.token_hex(24)`.")
    if settled == SHARE_DESIGN[4] or hexed == SHARE_DESIGN[8]:
        raise RuntimeError("the share-notes design changed: update these edits")
    record(cid, SHARE_IDEATE | SHARE_DESIGN | {4: settled, 8: hexed})
    S("check", cid, "design")
    S("phase", cid, "accredit", show=False)
    review(cid, show=True)
    S("phase", cid, "scrum", show=False)
    decide(cid, "design", show=True)
    S("phase", cid, "sprint", show=False)
    commit("share-notes: CR-001 applied")
    S("sprint-start", cid, "1")
    write("src/notes/sharing.py", SHARE_CODE)
    write("tests/test_sharing.py", SHARE_TESTS)
    built(cid, 1, "Links open and revoke, after CR-001 fixed the token alphabet.", "Run `python3 -m unittest`.")
    commit("share-notes: sprint 1")
    verify(cid, 1, show=True)
    decide(cid, "sprint", "1", show=True, read=True)
    S("status", cid)

    # ---------------------------------------------------------------- 6. retro: the lesson goes back into project.md
    mark("retro")
    S("phase", cid, "retro", show=False)
    full_retro(cid, "Shipped in one sprint, after a spike of two hours. One escaped unknown cost one amendment before any code was written.",
               "G1 and G2 are met. The support tag for copied notes is counted again in a month.",
               "The spike: nobody had to guess what the in-app browsers do.", "Nobody asked how the web router treats a path.", """
        | Lesson | Action | Applied to |
        |---|---|---|
        | URL handling was never questioned | Propose asks how every new URL is routed on web and mobile | project.md, Rules by Phase |
        """)
    commit("share-notes: retro")
    S("archive", cid)
    commit("archive share-notes")
    return "\n".join(R.log)
