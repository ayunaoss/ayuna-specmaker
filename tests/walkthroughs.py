"""Replays the walkthroughs in docs/ on a copy of examples/acme-notes and returns their transcripts.

Every command output a walkthrough shows comes from one of these runs, and the test suite checks that the
doc still matches it. Human gates are in chat mode so the runs are unattended, and a stub `buf` on PATH
stands in for the real tool. Not a test module itself: tests/test_docs_and_layout.py calls the replay_* functions.
"""
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "skills/specmaker/scripts/specmaker.py"
R = SimpleNamespace(w=Path(), env={}, log=[])   # the run in progress


def sh(cmd):
    return subprocess.run(cmd, shell=True, cwd=R.w, check=True, capture_output=True, text=True, env=R.env).stdout


def S(*args, show=True, ok=True):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=R.w, capture_output=True, text=True, env=R.env)
    if ok and r.returncode:
        raise RuntimeError(f"failed: S {' '.join(args)}\n{r.stdout}\n{r.stderr}")
    if not ok and not r.returncode:
        raise RuntimeError(f"expected a failure: S {' '.join(args)}\n{r.stdout}")
    if show:
        shown = " ".join(f'"{x}"' if " " in x else x for x in args)
        R.log.append(f"$ S {shown}\n{(r.stdout + r.stderr).rstrip()}\n")
    return r.stdout + r.stderr


def write(rel, text):
    p = R.w / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text).lstrip("\n"))


def commit(msg):
    sh(f"git add -A && git commit -qm {msg!r}")


def mark(title):
    R.log.append(f"#### {title}\n")


def verified(n):
    return (f"# Verification: sprint {n}\n\n## Design conformance\n\n| Design says | Source | Built at | Result |\n"
            "|---|---|---|---|\n| as designed | doc:lld.md | code | match |\n\n## Findings\n\nNone above a Nit.\n\nVerdict: PASS\n")


REVIEW = "# Readiness\n- Verdict: PASS\n\n## Findings\n\nNone above a Nit.\n"


def lite(cid, lld, system=None, specs=None, adrs=None, skip_specs=False):
    if not (R.w / f"specmaker/changes/{cid}").is_dir():
        S("new", cid, "--track", "lite", show=False)
    c = f"specmaker/changes/{cid}/"
    if skip_specs:
        S("set", cid, "skip_specs", "true", show=False)
    write(c + "lld.md", lld)
    if system:
        write(c + "system.md", system)
    for cap, text in (specs or {}).items():
        write(c + f"specs/{cap}/spec.md", text)
    for name, text in (adrs or {}).items():
        write(c + f"adrs/{name}", text)


def accredit(cid):
    c = f"specmaker/changes/{cid}/"
    S("phase", cid, "accredit", show=False)
    write(c + "reviews/accredit-r1-readiness.md", REVIEW)
    write(c + "accreditation.md", f"# Accreditation: {cid}\n\nApproved by Alex after the readiness review.\n")
    S("accredit", cid, "--verdict", "approved", "--by", "Alex", show=False)
    S("phase", cid, "scrum", show=False)


def plan(cid, backlog):
    write(f"specmaker/changes/{cid}/backlog.md", backlog)


def sprint(cid, code, show_gates=False):
    c = f"specmaker/changes/{cid}/"
    S("approve-plan", cid, "--by", "Alex", show=False)
    S("phase", cid, "sprint", show=False)
    commit(f"{cid}: design and plan")
    S("sprint-start", cid, "1", show=False)
    for rel, text in code.items():
        write(rel, text)
    bl = R.w / c / "backlog.md"
    bl.write_text(bl.read_text().replace("- [ ]", "- [x]"))
    write(c + "sprints/sprint-01.md", f"""
        # Sprint 1: {cid}

        > **TL;DR** Done.

        ## Sprint Goal
        Deliver {cid}.

        ## Committed Stories
        | Story | Points | Covers | Status |
        |---|---|---|---|
        | S1 | 2 | - | done |

        ## Progress
        - S1 done.

        ## Deviations

        ## Verification
        - Gates: PASS

        ## Sign-off
        """)
    write(c + "reviews/sprint-01-verification.md", verified(1))
    commit(f"{cid}: sprint 1")
    S("gates", cid, "1", show=show_gates)


def finish(cid, show_archive=False):
    S("signoff", cid, "1", "--by", "Alex", show=False)
    S("phase", cid, "retro", show=False)
    write(f"specmaker/changes/{cid}/retro.md", f"# Retro: {cid}\n\n- Nothing to carry forward.\n")
    S("archive", cid, show=show_archive)
    commit(f"archive {cid}")


def start(work: Path, areas: str = "") -> None:
    """Acme Notes after walkthrough 1: a fresh git copy of the example with its change archived."""
    R.w, R.log = work, []
    R.env = dict(os.environ, PATH=f"{work}/.bin:" + os.environ["PATH"])
    if R.w.exists():
        shutil.rmtree(R.w)
    shutil.copytree(REPO / "examples/acme-notes", R.w)
    sh("git init -q -b main && git config user.email alex@example.com && git config user.name Alex")
    write(".bin/buf", "#!/bin/sh\nexit 0\n")
    os.chmod(R.w / ".bin/buf", 0o755)
    write(".gitignore", (R.w / ".gitignore").read_text() + ".bin/\n")
    commit("acme notes")
    S("archive", "idle-session-timeout", show=False)
    pm = R.w / "specmaker/project.md"
    pm.write_text(pm.read_text().replace("- Human gates: terminal", "- Human gates: chat")
                  .replace("- SESS: identity/session\n", "- SESS: identity/session\n" + areas))
    commit("archive idle-session-timeout")


def replay_system(work: Path) -> str:
    """docs/walkthrough-system.md: Acme Notes grows into a system, planned with a roadmap."""
    start(work, "- NOTE: notes/storage\n- SRCH: notes/search\n")

    # ---------------------------------------------------------------- 1. roadmap and map
    mark("roadmap and map")
    write("specmaker/roadmap.md", """
        # Roadmap

        Acme Notes grows from one service into a small system. Each milestone is
        agreed with product before work on it starts.

        ## Milestone: m1-shared-core
        - Goal: note storage is a library that the API and later parts share.
        - Changes: extract-notes-core

        ## Milestone: m2-search
        - Goal: users find their notes by text.
        - Changes: search-contracts, search-service, reindex-tool

        ## Milestone: m3-admin
        - Goal: operators manage accounts from a command line tool.
        - Changes: admin-cli
        """)
    write("specmaker/system.md", """
        ---
        schema: 1
        shared:
          - README.md
          - AGENTS.md
          - .gitignore
          - tests/
        ---
        # System map

        ## Components

        ### Component: notes-api
        - Kind: application
        - Path: src/notes
        - Capabilities: identity/session
        - Depends on: none
        """)
    S("system", "--lint")
    S("system")
    S("roadmap")
    commit("adopt system map and roadmap")

    # ---------------------------------------------------------------- 2. m1: extract-notes-core
    mark("extract-notes-core design")
    S("new", "extract-notes-core", "--track", "lite")
    lite("extract-notes-core", """
        # LLD: extract notes-core

        > **TL;DR** Move note storage into a library, `libs/notes-core`, that the API
        > imports. Search and the admin tool will import it too.

        ## 1. Architecture
        `notes_core.NoteStore` keeps notes per owner. `notes-api` imports it.

        ## 2. Interfaces and Contracts
        `libs/notes-core/notes_core/__init__.py` is the library's public surface, a
        new contract. It has no users yet, so it needs no declaration.

        ## 3. Test Strategy
        Unit tests in `libs/notes-core/tests`, run by the library's own gate.

        ## 4. File Boundary
        - libs/notes-core/notes_core/__init__.py
        - libs/notes-core/tests/test_store.py
        - src/notes/notes.py
        """, system="""
        ## ADDED Components

        ### Component: notes-core
        - Kind: library
        - Path: libs/notes-core
        - Capabilities: notes/storage
        - Depends on: none
        - Contracts:
          - api: `libs/notes-core/notes_core/__init__.py`
        - Gates:
          - test: `python3 -m unittest discover -s tests`

        ## MODIFIED Components

        ### Component: notes-api
        - Kind: application
        - Path: src/notes
        - Capabilities: identity/session
        - Depends on: notes-core
        """, specs={"notes/storage": """
        # notes/storage

        ## Purpose

        Keeps each user's notes, so every part of Acme Notes reads and writes them the same way.

        ## ADDED Requirements

        ### Requirement: [NOTE-01] Notes belong to their owner
        The system SHALL return a user's notes only to that user.

        #### Scenario: [NOTE-01.1] Another user's notes stay hidden
        - **GIVEN** Alex has saved a note
        - **WHEN** Dana lists her notes
        - **THEN** Alex's note is not among them
        """})
    S("system", "--change", "extract-notes-core")
    S("check", "extract-notes-core", "design")
    S("status", "extract-notes-core")

    mark("out of order")
    S("new", "search-service", "--track", "lite")
    S("roadmap")

    mark("extract-notes-core sprint")
    accredit("extract-notes-core")
    plan("extract-notes-core", """
        # Backlog: extract-notes-core

        > **TL;DR** One story: the note store becomes a library the API uses.

        #### S1 - As a developer, I want one note store, so that every part reads notes the same way
        - **Covers**: NOTE-01.1
        - **Points**: 2
        - **Priority**: Must
        - **Type**: story
        - [ ] T1.1 Write a failing test for NOTE-01.1 - files: libs/notes-core/tests/test_store.py
        - [ ] T1.2 Implement NoteStore - files: libs/notes-core/notes_core/__init__.py
        - [ ] T1.3 Use NoteStore in the API - files: src/notes/notes.py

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
                def test_other_users_notes_stay_hidden(self) -> None:
                    # covers: NOTE-01.1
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
    lite("search-contracts", """
        # LLD: search contracts

        > **TL;DR** The search API is defined once, in `proto/`, and code for each
        > language is generated from it.

        ## 1. Architecture
        `proto/` holds the `.proto` files and `buf.yaml`. It has no behaviour of its
        own: it is a contract library.

        ## 2. Interfaces and Contracts
        `proto/acme/search/v1/search.proto` is new, so it needs no declaration.

        ## 3. Test Strategy
        `buf lint` and `buf breaking` run as the component's gates.

        ## 4. File Boundary
        - proto/buf.yaml
        - proto/acme/search/v1/search.proto
        """, system="""
        ## ADDED Components

        ### Component: search-proto
        - Kind: library
        - Path: proto
        - Capabilities: none
        - Depends on: none
        - Contracts:
          - search: `proto/acme/search/v1/search.proto`
        - Gates:
          - lint: `buf lint`
          - breaking: `buf breaking --against '../.git#branch=main,subdir=proto'`
        """, skip_specs=True)
    S("system", "--change", "search-contracts")
    accredit("search-contracts")
    plan("search-contracts", """
        # Backlog: search-contracts

        > **TL;DR** One enabler: the search API definition.

        #### S1 - Define the search API
        - **Points**: 1
        - **Priority**: Must
        - **Type**: enabler
        - [ ] T1.1 Write search.proto and buf.yaml - files: proto/buf.yaml, proto/acme/search/v1/search.proto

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
    lite("search-service", """
        # LLD: search service

        > **TL;DR** A small service that answers the search API from notes-core.

        ## 1. Architecture
        `apps/search` imports notes-core for storage and the code generated from
        `proto/` for its API.

        ## 2. Interfaces and Contracts
        `apps/search/openapi.yaml` is the service's HTTP contract (new).

        ## 3. Test Strategy
        Unit tests in `apps/search/tests`.

        ## 4. File Boundary
        - apps/search/search.py
        - apps/search/openapi.yaml
        - apps/search/tests/test_search.py
        """, system="""
        ## ADDED Components

        ### Component: search-service
        - Kind: application
        - Path: apps/search
        - Capabilities: notes/search
        - Depends on: notes-core, search-proto
        - Contracts:
          - http: `apps/search/openapi.yaml`
        - Gates:
          - test: `python3 -m unittest discover -s tests`
        """, specs={"notes/search": """
        # notes/search

        ## Purpose

        Lets a user find their own notes by the words in them.

        ## ADDED Requirements

        ### Requirement: [SRCH-01] Search finds a user's own notes
        The system SHALL return the user's notes that contain every search word, and no one else's.

        #### Scenario: [SRCH-01.1] Matching note is found
        - **GIVEN** Alex has a note "buy milk"
        - **WHEN** Alex searches for "milk"
        - **THEN** that note is returned
        """})
    S("check", "search-service", "design")
    accredit("search-service")
    plan("search-service", """
        # Backlog: search-service

        > **TL;DR** One story: search by text.

        #### S1 - As a user, I want to search my notes, so that I find them quickly
        - **Covers**: SRCH-01.1
        - **Points**: 3
        - **Priority**: Must
        - **Type**: story
        - [ ] T1.1 Write a failing test for SRCH-01.1 - files: apps/search/tests/test_search.py
        - [ ] T1.2 Implement search - files: apps/search/search.py, apps/search/openapi.yaml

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
                def test_matching_note_is_found(self) -> None:
                    # covers: SRCH-01.1
                    self.assertEqual(search(["buy milk", "call Dana"], "milk"), ["buy milk"])
            '''})
    finish("search-service")
    S("system")

    # ---------------------------------------------------------------- 5. m2: a breaking contract change
    mark("search-paging")
    roadmap = R.w / "specmaker/roadmap.md"
    roadmap.write_text(roadmap.read_text().replace("- Changes: search-contracts, search-service, reindex-tool",
                                                   "- Changes: search-contracts, search-service, search-paging, reindex-tool"))
    commit("roadmap: add search-paging to m2")
    S("new", "search-paging", "--track", "lite")
    lld_paging = """
        # LLD: search paging

        > **TL;DR** Search returns results a page at a time. The response message
        > changes shape, which breaks every caller of the search API.

        ## 1. Architecture
        `SearchResponse` returns `hits` with a `next_page` token.

        ## 2. Interfaces and Contracts
        {decl}

        ## 3. Test Strategy
        `buf breaking` is expected to fail against main; the ADR records why.

        ## 4. File Boundary
        - proto/acme/search/v1/search.proto
        - apps/search/search.py
        """
    lite("search-paging", lld_paging.replace("{decl}", "The search response gains paging."), skip_specs=True)
    backlog_paging = """
        # Backlog: search-paging

        > **TL;DR** Change the search API{extra_tldr}.

        #### S1 - Page search results
        - **Points**: 2
        - **Priority**: Must
        - **Type**: enabler
        - [ ] T1.1 Add paging to search.proto - files: proto/acme/search/v1/search.proto
        {extra_task}
        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Search pages its results | S1 | 2 |
        """
    plan("search-paging", backlog_paging.replace("{extra_tldr}", "").replace("{extra_task}", ""))
    S("check", "search-paging", "backlog", ok=False)
    lite("search-paging", lld_paging.replace("{decl}", "- search-proto/search: breaking"), skip_specs=True)
    S("check", "search-paging", "design", ok=False)
    lite("search-paging", lld_paging.replace("{decl}", "- search-proto/search: breaking (ADR 0003)"), skip_specs=True,
         adrs={"0003-page-search-results.md": """
        # ADR-0003: Page search results

        - Status: Accepted
        - Date: 2026-12-02

        ## Context
        Large accounts return thousands of hits in one response.

        ## Decision Drivers
        - response size

        ## Options Considered
        ### Option 1: page the response
        - Pros: one API; Cons: breaks every caller
        ### Option 2: add a second RPC and keep the old one
        - Pros: nothing breaks; Cons: two APIs to keep forever

        ## Decision
        Option 1. There is one caller, search-service, and it changes in this change.

        ## Consequences
        - search-service is updated in the same change.
        """})
    S("check", "search-paging", "design")
    S("check", "search-paging", "backlog", ok=False)
    plan("search-paging", backlog_paging.replace("{extra_tldr}", " and its one caller")
         .replace("{extra_task}", "- [ ] T1.2 Read paged results in search-service - files: apps/search/search.py\n"))
    S("check", "search-paging", "backlog")
    S("impact", "search-paging")
    accredit("search-paging")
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
            '''}, show_gates=True)
    finish("search-paging")

    # ---------------------------------------------------------------- 6. m2: reindex-tool, completing the milestone
    mark("reindex-tool")
    S("new", "reindex-tool", "--track", "lite", show=False)
    lite("reindex-tool", """
        # LLD: reindex tool

        > **TL;DR** An operator tool that rebuilds the search index after a restore.

        ## 1. Architecture
        `tools/reindex` calls the search service's HTTP API.

        ## 2. Interfaces and Contracts
        It uses `search-service/http`; neither contract changes.

        ## 3. Test Strategy
        A unit test for the batching logic.

        ## 4. File Boundary
        - tools/reindex/reindex.py
        - tools/reindex/tests/test_reindex.py
        """, system="""
        ## ADDED Components

        ### Component: reindex
        - Kind: tool
        - Path: tools/reindex
        - Supports: search-service
        - Uses: search-service/http
        - Gates:
          - test: `python3 -m unittest discover -s tests`
        """, skip_specs=True)
    accredit("reindex-tool")
    plan("reindex-tool", """
        # Backlog: reindex-tool

        > **TL;DR** One chore: the reindex tool.

        #### S1 - Rebuild the search index
        - **Points**: 1
        - **Priority**: Should
        - **Type**: chore
        - [ ] T1.1 Write the tool and its test - files: tools/reindex/reindex.py, tools/reindex/tests/test_reindex.py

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
    S("system")
    S("system", "--lint")
    S("doctor")
    return "\n".join(R.log)


def replay_tracks(work: Path) -> str:
    """docs/walkthrough-tracks.md: one Monday's requests, triaged as skip, lite and full."""
    start(work)

    # ---------------------------------------------------------------- 1. skip: a README fix
    mark("skip")
    S("status")
    readme = R.w / "README.md"
    readme.write_text(readme.read_text() + "\nRun the example's tests:\n\n```bash\n"
                      "PYTHONPATH=src python3 -m unittest discover -s tests\n```\n")
    commit("docs: say how to run the example's tests")

    # ---------------------------------------------------------------- 2. lite: rename an error reason
    mark("lite")
    S("spec", "SESS-02")
    S("new", "idle-reason-code", "--track", "lite")
    c = "specmaker/changes/idle-reason-code/"
    write(c + "lld.md", """
        # LLD: idle reason code

        > **TL;DR** An idle session is rejected with reason `session_idle_timeout`
        > instead of `session_expired`, so clients can tell idle from lifetime.

        ## 1. Architecture
        `SessionStore.validate` raises `SessionExpired("session_idle_timeout")`.
        """)
    S("check", "idle-reason-code", "design", ok=False)
    write(c + "lld.md", """
        # LLD: idle reason code

        > **TL;DR** An idle session is rejected with reason `session_idle_timeout`
        > instead of `session_expired`, so clients can tell idle from lifetime.

        ## 1. Architecture
        `SessionStore.validate` raises `SessionExpired("session_idle_timeout")`.
        Nothing else changes.

        ## 2. Interfaces
        The 401 reason for an idle session changes. The mobile app is the only
        client that reads it, and ships the new value in the same release.

        ## 3. Test Strategy
        The existing SESS-02.3 test asserts the new reason.

        ## 4. File Boundary
        - src/notes/session.py
        - tests/test_session.py
        """)
    living = (R.w / "specmaker/specs/identity/session/spec.md").read_text()
    req = living[living.index("### Requirement: [SESS-02]"):living.index("### Requirement: [SESS-03]")]
    write(c + "specs/identity/session/spec.md",
          "# identity/session\n\n## MODIFIED Requirements\n\n"
          + req.replace("reason `session_expired`", "reason `session_idle_timeout`"))
    S("check", "idle-reason-code", "design")
    S("phase", "idle-reason-code", "accredit")
    write(c + "reviews/accredit-r1-readiness.md", REVIEW)
    write(c + "accreditation.md", "# Accreditation: idle-reason-code\n\nApproved by Alex after the readiness review.\n")
    S("accredit", "idle-reason-code", "--verdict", "approved", "--by", "Alex")
    S("phase", "idle-reason-code", "scrum", show=False)
    backlog = """
        # Backlog: idle-reason-code

        > **TL;DR** One story, one sprint.

        #### S1 - As the mobile app, I want a distinct idle reason, so that I can explain why the user was signed out
        - **Covers**: {covers}
        - **Points**: 1
        - **Priority**: Must
        - **Type**: story
        - [ ] T1.1 Assert the new reason in the SESS-02.3 test - files: tests/test_session.py
        - [ ] T1.2 Raise the new reason - files: src/notes/session.py

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Idle sessions report their own reason | S1 | 1 |
        """
    write(c + "backlog.md", backlog.replace("{covers}", "SESS-02.3"))
    S("check", "idle-reason-code", "backlog", ok=False)
    write(c + "backlog.md", backlog.replace("{covers}", "SESS-02.1, SESS-02.2, SESS-02.3"))
    S("check", "idle-reason-code", "backlog")
    S("phase", "idle-reason-code", "sprint")
    commit("idle-reason-code: design and plan")

    # ---------------------------------------------------------------- 3. a skip while a change is in flight
    mark("skip in flight")
    clock = R.w / "src/notes/clock.py"
    clock.write_text(clock.read_text() + "\n# The clock is injected so tests can move time (ADR 0002).\n")
    commit("clock: say why the clock is injected")
    S("sprint-start", "idle-reason-code", "1", ok=False)
    S("sprint-start", "idle-reason-code", "1", "--accept-prior", "comment-only fix in clock.py, no behaviour change",
      "--by", "Alex")

    # ---------------------------------------------------------------- the lite sprint and archive
    session = R.w / "src/notes/session.py"
    session.write_text(session.read_text().replace('raise SessionExpired("session_expired")',
                                                   'raise SessionExpired("session_idle_timeout")'))
    tests = R.w / "tests/test_session.py"
    tests.write_text(tests.read_text().replace('"session_expired"', '"session_idle_timeout"'))
    bl = R.w / c / "backlog.md"
    bl.write_text(bl.read_text().replace("- [ ]", "- [x]"))
    write(c + "sprints/sprint-01.md", """
        # Sprint 1: idle-reason-code

        > **TL;DR** Done.

        ## Sprint Goal
        Idle sessions report their own reason.

        ## Committed Stories
        | Story | Points | Covers | Status |
        |---|---|---|---|
        | S1 | 1 | SESS-02.1, SESS-02.2, SESS-02.3 | done |

        ## Progress
        - S1 done.

        ## Deviations

        ## Verification
        - Gates: PASS

        ## Sign-off
        """)
    write(c + "reviews/sprint-01-verification.md", verified(1))
    commit("idle-reason-code: sprint 1")
    S("gates", "idle-reason-code", "1")
    S("signoff", "idle-reason-code", "1", "--by", "Alex")
    S("phase", "idle-reason-code", "retro", show=False)
    write(c + "retro.md", "# Retro: idle-reason-code\n\n- A one-line code change was still a spec change.\n")
    S("archive", "idle-reason-code")
    commit("archive idle-reason-code")

    # ---------------------------------------------------------------- 4. full: share notes
    mark("full")
    S("new", "share-notes", "--track", "full")
    S("status", "share-notes")
    S("check", "share-notes", "hld", ok=False)
    write("specmaker/changes/share-notes/backlog.md", """
        # Backlog: share-notes

        > **TL;DR** Draft.

        #### S1 - As a user, I want to share a note, so that a teammate can read it
        - **Points**: 3
        - **Priority**: Must
        - **Type**: enabler
        - [ ] T1.1 Add a share table - files: src/notes/sharing.py

        ## Sprint Plan

        | Sprint | Goal | Stories | Points |
        |---|---|---|---|
        | 1 | Notes can be shared | S1 | 3 |
        """)
    S("check", "share-notes", "backlog", ok=False)

    # ---------------------------------------------------------------- 5. the wrong track
    mark("wrong track")
    S("new", "note-templates", "--track", "lite")
    S("set", "note-templates", "track", "full")
    S("status", "note-templates")
    return "\n".join(R.log)


# ==================================================================== walkthrough 4: unknowns, probes and spikes
SHARE_HLD = """
    # HLD: Share notes

    > **TL;DR** A note's owner creates a read-only link that a teammate opens
    > without signing in, and can revoke it. Four unknowns; one needs real phones.

    - Change: `share-notes`
    - Author: Alex
    - Status: Draft

    ## 1. Problem Statement
    Users paste note text into chat to share it. Copies go stale and cannot be withdrawn.

    ## 2. Users and Stakeholders
    Note owners; teammates who read; Dana (product); Priya (mobile).

    ## 3. Goals
    - G1: a teammate reads a shared note from a link, on web and mobile.
    - G2: the owner can withdraw a link at any time.

    ## 4. Non-Goals
    - NG1: no editing through a link; read-only.
    - NG2: no sharing outside the workspace.

    ## 5. Success Measures
    | Measure | Baseline | Target | How measured |
    |---|---|---|---|
    | Notes pasted into chat | 40 a week | under 10 a week | support survey after a month |

    ## 6. Constraints and Assumptions
    The mobile apps open links in their in-app browser and cannot ship a release this month.

    ## 7. Solution Overview
    A share link carries a random token. Opening it shows the note read-only. Revoking deletes the token.

    ## 8. Alternatives Weighed
    ### A1: invite the teammate to the note
    - Why not: needs accounts and permissions per note; a much larger change.

    ## 9. Risks and Unknowns
    | Risk | Likelihood | Impact | Mitigation |
    |---|---|---|---|
    | A link leaks into a public channel | medium | medium | links are revocable |

    | ID | Unknown | Affects | Class | Answer, assumption or tripwire |
    |---|---|---|---|---|
    | U1 | Can a share link reuse the session token machinery? | G1 | resolve | |
    | U2 | Does signing out end all of a user's sessions, or one? | G2 | probe | |
    | U3 | Does the token survive the mobile apps' in-app browser? | G1 | spike | |
    | U4 | Do teammates share links only inside the workspace? | NG2 | assume | |

    ## 10. Key Decisions Carried Forward
    Read-only links (L-001).
    """

SHARE_LLD = """
    # LLD: Share notes

    > **TL;DR** `ShareLinks` keeps link tokens apart from sessions (ADR 0001),
    > opens a note read-only, and revokes per link. One spike, on real phones, runs first.

    - Change: `share-notes`
    - HLD: [hld.md](hld.md)

    ## 1. Context and Scope
    Delivers G1 and G2 of the HLD.

    ## 2. Architecture
    New module `src/notes/sharing.py` with class `ShareLinks`. It does not use `SessionStore` (U1, ADR 0001).

    ## 3. Data Model
    In memory: token (str) -> note id (str). Tokens come from `secrets.token_urlsafe(24)`.

    ## 4. Interfaces and Contracts
    `ShareLinks.create(note_id) -> token`, `open(token) -> note_id`, `revoke(token)`.
    Link format: `https://notes.acme.test/s/<token>`: the token is a path segment (U3).

    ## 5. Behaviour and Error Handling
    An unknown token raises `ShareNotFound("share_not_found")`; a revoked one raises
    `ShareNotFound("share_revoked")`.

    ## 6. Cross-Cutting Concerns
    Security: tokens are 24 random bytes; they never appear in logs.

    ## 7. Technology and Deployment
    Python standard library only. No configuration keys.

    ## 8. Alternatives Considered
    Reuse session tokens: rejected (U1, ADR 0001).

    ## 9. Test Strategy
    Unit tests in `tests/test_sharing.py`, named with scenario IDs.

    ## 10. Migration and Rollout
    N/A - a new module with no stored data.

    ## 11. Implementation Phases
    | Phase | Delivers | Scenarios | Exit check |
    |---|---|---|---|
    | P1 | U3 answered on real phones | - | spike note written |
    | P2 | Links open and revoke | SHARE-01.1, SHARE-01.2, SHARE-02.1 | tests pass |

    ## 12. File Boundary
    | Path | C/M/D | Phase | Note |
    |---|---|---|---|
    | docs/share-links.md | C | P1 | spike result |
    | src/notes/sharing.py | C | P2 | |
    | tests/test_sharing.py | C | P2 | |

    ## 13. Risks and Mitigations
    | Risk | Likelihood | Impact | Mitigation | Owner |
    |---|---|---|---|---|
    | A link leaks | medium | medium | revoke per link | Dana |

    ## 14. Unknowns
    | ID | Unknown | Affects | Class | Answer, assumption or tripwire |
    |---|---|---|---|---|
    | U1 | Can a share link reuse the session token machinery? | ADR 0001 | resolve | No: `SessionStore.validate` returns a user id and refreshes the idle timer (src/notes/session.py), so a link would sign the reader in. L-002 |
    | U2 | Does signing out end all of a user's sessions, or one? | SHARE-02 | probe | One: `sign_out` ends only the token given, so revoking a link cannot ride on sign-out (probes/U2-sign-out-scope.md) |
    | U3 | Does the token survive the mobile apps' in-app browser? | SHARE-01 | spike | Assumed: a path segment survives on iOS and Android. Fallback: a query parameter, which the server also reads |
    | U4 | Do teammates share links only inside the workspace? | NG2 | assume | Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches |

    ## 15. Traceability
    | Capability | Requirements | HLD goal |
    |---|---|---|
    | notes/sharing | SHARE-01, SHARE-02 | G1, G2 |
    """

SHARE_SPEC = """
    # notes/sharing

    ## Purpose

    Lets a note's owner give a teammate read-only access through a link, and withdraw it.

    ## ADDED Requirements

    ### Requirement: [SHARE-01] Open a shared note
    The system SHALL let anyone holding a valid share link read the linked note without signing in.

    #### Scenario: [SHARE-01.1] A valid link opens the note
    - **GIVEN** a link created for note n1
    - **WHEN** the link is opened
    - **THEN** note n1 is returned read-only

    #### Scenario: [SHARE-01.2] An unknown link is refused
    - **WHEN** a link that was never created is opened
    - **THEN** it is refused with `share_not_found`

    ### Requirement: [SHARE-02] Revoke a link
    The system SHALL refuse a link after its owner revokes it.

    #### Scenario: [SHARE-02.1] A revoked link is refused
    - **GIVEN** a revoked link
    - **WHEN** it is opened
    - **THEN** it is refused with `share_revoked`
    """

SHARE_ADR = """
    # ADR-0001: Share links are their own tokens, not sessions

    - Status: Accepted

    ## Context
    A reader opens a shared note without signing in (U1).

    ## Decision Drivers
    - a link must never sign anyone in

    ## Options Considered
    ### Option 1: reuse SessionStore tokens
    - Cons: validate() returns a user and refreshes the idle timer.
    ### Option 2: a separate ShareLinks store
    - Pros: a link grants one note, nothing else.

    ## Decision
    Option 2.

    ## Consequences
    A second token store to keep in memory.
    """

SHARE_BACKLOG = """
    # Backlog: share-notes

    > **TL;DR** One spike on real phones, then the links. {sprints} sprint(s).

    ## E1 - Notes can be shared

    ### F1 - Share links

    #### S1 - As the team, we want to know whether the token survives the in-app browser, so that links work on phones
    - **Points**: 2
    - **Priority**: Must
    - **Type**: spike
    - **Resolves**: U3
    - [ ] T1.1 Open a test link in the iOS and Android apps; record what arrives - files: docs/share-links.md - owner: human

    #### S2 - As a teammate, I want to open a shared note, so that I can read it without an account
    - **Covers**: SHARE-01.1, SHARE-01.2
    - **Points**: 3
    - **Priority**: Must
    {depends}- [ ] T2.1 Write failing tests for SHARE-01.1, SHARE-01.2 - files: tests/test_sharing.py
    - [ ] T2.2 Create and open links - files: src/notes/sharing.py

    #### S3 - As an owner, I want to revoke a link, so that a leaked link stops working
    - **Covers**: SHARE-02.1
    - **Points**: 2
    - **Priority**: Must
    - **Depends**: S2
    - [ ] T3.1 Write failing tests for SHARE-02.1 - files: tests/test_sharing.py
    - [ ] T3.2 Revoke links - files: src/notes/sharing.py

    ## Sprint Plan

    | Sprint | Goal | Stories | Points |
    |---|---|---|---|
    {plan}
    """

SHARE_CODE = '''"""Share links for notes (notes/sharing: SHARE-01, SHARE-02). Separate from sessions: ADR 0001."""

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
        """covers: SHARE-01.1"""
        self.assertEqual(self.links.open(self.links.create("n1")), "n1")

    def test_unknown_link_refused__SHARE_01_2(self) -> None:
        """covers: SHARE-01.2"""
        with self.assertRaises(ShareNotFound) as e:
            self.links.open("nope")
        self.assertEqual(e.exception.reason, "share_not_found")

    def test_revoked_link_refused__SHARE_02_1(self) -> None:
        """covers: SHARE-02.1"""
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


def sprint_file(cid, n, goal, rows, progress, deviations=""):
    write(f"specmaker/changes/{cid}/sprints/sprint-{n:02d}.md", f"""
        # Sprint {n}: {cid}

        > **TL;DR** {goal}

        ## Sprint Goal
        {goal}

        ## Committed Stories
        | Story | Points | Covers | Status |
        |---|---|---|---|
        {rows}

        ## Progress
        {progress}

        ## Deviations
        {deviations}

        ## Verification
        - Gates: PASS

        ## Sign-off
        """)


def replay_unknowns(work: Path) -> str:
    """docs/walkthrough-unknowns.md: the full-track 'share notes' change, with unknowns settled before the lock."""
    start(work, "- SHARE: notes/sharing\n")
    cid, c = "share-notes", "specmaker/changes/share-notes/"

    # ---------------------------------------------------------------- 1. ideate: the register starts in the HLD
    mark("hld")
    S("new", cid, "--track", "full")
    S("ledger", cid, "--kind", "decision", "Links are read-only; editing through a link is out of scope.", show=False)
    write(c + "hld.md", SHARE_HLD)
    S("check", cid, "hld")
    S("phase", cid, "propose", show=False)

    # ---------------------------------------------------------------- 2. propose: resolve, probe, then design
    mark("propose")
    S("ledger", cid, "--kind", "answer", "U1: SessionStore.validate returns a user id and refreshes the idle "
      "timer, so a share link cannot reuse it.", show=False)
    write(c + "lld.md", SHARE_LLD)
    write(c + "specs/notes/sharing/spec.md", SHARE_SPEC)
    write(c + "adrs/0001-share-links-are-not-sessions.md", SHARE_ADR)
    S("check", cid, "design", ok=False)
    write(c + "probes/U2/probe.py", PROBE)
    out = sh(f"PYTHONPATH=src python3 {c}probes/U2/probe.py")
    expected = "first token after sign_out: session_invalid\nsecond token after sign_out: valid for u1\n"
    if out != expected:
        raise RuntimeError(f"probe U2 output changed:\n{out}")
    R.log.append(f"$ PYTHONPATH=src python3 {c}probes/U2/probe.py\n{out}")
    write(c + "probes/U2-sign-out-scope.md", f"""
        # Probe U2: does signing out end all of a user's sessions?

        - Unknown: U2 in [lld.md](../lld.md)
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
    S("check", cid, "design")
    S("phase", cid, "accredit", show=False)

    # ---------------------------------------------------------------- 3. accredit: one decision for design and plan
    mark("accredit")
    pm = R.w / "specmaker/project.md"
    text = pm.read_text()
    if "- Max amendments per change: 3\n" not in text:
        raise RuntimeError("the example's project.md changed: update this edit")
    pm.write_text(text.replace("- Max amendments per change: 3\n",
                               "- Max amendments per change: 3\n- Plan approval timing: with-verdict\n"))
    for lens in ("consistency", "readiness"):
        write(c + f"reviews/accredit-r1-{lens}.md", REVIEW)
    write(c + "accreditation.md", "# Accreditation: share-notes\n\nStandard preset; no Blockers. "
          "Open unknowns: U3 (spike, fallback: query parameter), U4 (assume, tripwire: support).\n")
    S("status", cid)
    rows1 = "| 1 | Links open and revoke | S1, S2, S3 | 7 |"
    write(c + "backlog.md", SHARE_BACKLOG.replace("{sprints}", "1").replace("{depends}", "").replace("{plan}", rows1))
    S("check", cid, "backlog", ok=False)
    rows2 = "| 1 | We know links work on phones | S1 | 2 |\n    | 2 | Links open and revoke | S2, S3 | 5 |"
    write(c + "backlog.md", SHARE_BACKLOG.replace("{sprints}", "2").replace("{depends}", "- **Depends**: S1\n    ")
          .replace("{plan}", rows2))
    S("check", cid, "backlog")
    S("accredit", cid, "--verdict", "approved", "--by", "Alex")
    S("phase", cid, "scrum", show=False)
    S("status", cid)
    S("phase", cid, "sprint")
    commit("share-notes: design and plan")

    # ---------------------------------------------------------------- 4. sprint 1: the spike
    mark("spike")
    S("sprint-start", cid, "1")
    write("docs/share-links.md", """
        # Share links on phones (spike S1, U3)

        Priya opened `https://notes.acme.test/s/<token>` in both apps on 2026-12-14.
        iOS and Android both delivered the full path; Android dropped a `#fragment`.
        The working assumption holds: the token stays a path segment. No fallback needed.
        """)
    bl = R.w / c / "backlog.md"
    bl.write_text(bl.read_text().replace("- [ ] T1.1", "- [x] T1.1"))
    S("ledger", cid, "--kind", "answer", "U3 (spike S1): a path segment survives both in-app browsers; the "
      "assumption holds and the plan stands.")
    sprint_file(cid, 1, "We know links work on phones.", "| S1 | 2 | - | done |",
                "- S1: U3 answered, see docs/share-links.md.")
    write(c + "reviews/sprint-01-verification.md", verified(1))
    commit("share-notes: sprint 1")
    S("gates", cid, "1", show=False)
    S("signoff", cid, "1", "--by", "Alex")

    # ---------------------------------------------------------------- 5. sprint 2: an unknown nobody listed
    mark("escaped")
    S("sprint-start", cid, "2")
    S("ledger", cid, "--kind", "escaped", "The web router lower-cases URL paths (Kim, web team), so the mixed-case "
      "tokens of token_urlsafe break on the web. Not in the register; affects SHARE-01 and LLD section 3.")
    S("cr", "add", cid, "--title", "Share tokens must survive a lower-casing router", "--by", "Kim",
      "--reason", "The web router lower-cases paths; LLD section 3 fixes token_urlsafe.", "--blocker")
    S("impact", cid, show=False)
    S("cr", "decide", cid, "CR-001", "--outcome", "amend", "--reason", "Wrong token alphabet in the LLD; no code yet.",
      "--by", "Alex")
    S("amend", cid, "--cr", "CR-001", "--to", "propose", "--reason", "token alphabet (escaped unknown, CR-001)")
    lld_text = (R.w / c / "lld.md").read_text()
    lld_text = lld_text.replace("Tokens come from `secrets.token_urlsafe(24)`.",
                                "Tokens are lower-case hex from `secrets.token_hex(24)` (U5).")
    lld_text = lld_text.replace(
        "\n\n## 15. Traceability",
        "\n| U5 | Does every client keep the token's letter case? | SHARE-01 | resolve | No: the web router "
        "lower-cases paths (Kim, CR-001); tokens are lower-case hex |\n\n## 15. Traceability")
    (R.w / c / "lld.md").write_text(lld_text)
    S("check", cid, "design")
    S("phase", cid, "accredit", show=False)
    for lens in ("consistency", "readiness"):
        write(c + f"reviews/accredit-r2-{lens}.md", REVIEW)
    S("accredit", cid, "--verdict", "approved", "--by", "Alex")
    S("phase", cid, "scrum", show=False)
    S("phase", cid, "sprint", show=False)
    commit("share-notes: CR-001 applied")
    S("sprint-start", cid, "2")
    write("src/notes/sharing.py", SHARE_CODE)
    write("tests/test_sharing.py", SHARE_TESTS)
    bl.write_text(bl.read_text().replace("- [ ]", "- [x]"))
    sprint_file(cid, 2, "Links open and revoke.", "| S2 | 3 | SHARE-01.1, SHARE-01.2 | done |\n        "
                "| S3 | 2 | SHARE-02.1 | done |", "- S2, S3 done, after CR-001 fixed the token alphabet.")
    write(c + "reviews/sprint-02-verification.md", verified(2))
    commit("share-notes: sprint 2")
    S("gates", cid, "2")
    S("signoff", cid, "2", "--by", "Alex")
    S("status", cid)

    # ---------------------------------------------------------------- 6. retro: the lesson goes back into project.md
    mark("retro")
    S("phase", cid, "retro", show=False)
    write(c + "retro.md", """
        # Retro: share-notes

        > **TL;DR** Shipped in two sprints. One escaped unknown cost one amendment before any code was written.

        ## Metrics

        | Measure | Value |
        |---|---|
        | Sprints planned / run | 2 / 2 |
        | Amendments (re-accreditations) | 1 (CR-001) |
        | Unknowns registered: resolve / probe / spike / assume | 2 / 1 / 1 / 1 (U5 added by CR-001) |
        | Escaped unknowns (found after accreditation) | 1: the web router lower-cases paths |

        ## Lessons and Actions

        | Lesson | Action | Applied to |
        |---|---|---|
        | URL handling was never questioned | Propose asks how every new URL is routed on web and mobile | project.md, Rules by Phase |
        """)
    S("archive", cid)
    commit("archive share-notes")
    return "\n".join(R.log)
