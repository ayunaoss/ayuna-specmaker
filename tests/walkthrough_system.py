"""Replays docs/walkthrough-system.md on a copy of examples/acme-notes and returns the transcript.

Every command output the walkthrough shows comes from this run, and the test suite checks that the doc
still matches it. Human gates are in chat mode so the run is unattended, and a stub `buf` on PATH stands
in for the real tool. Not a test module itself: tests/test_specmaker.py calls replay().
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
        R.log.append(f"$ S {' '.join(args)}\n{(r.stdout + r.stderr).rstrip()}\n")
    return r.stdout + r.stderr


def write(rel, text):
    p = R.w / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text).lstrip("\n"))


def commit(msg):
    sh(f"git add -A && git commit -qm {msg!r}")


def mark(title):
    R.log.append(f"#### {title}\n")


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
    write(c + "reviews/sprint-01-verification.md", "# Verification: sprint 1\n\nVerdict: PASS\n")
    commit(f"{cid}: sprint 1")
    S("gates", cid, "1", show=show_gates)


def finish(cid, show_archive=False):
    S("signoff", cid, "1", "--by", "Alex", show=False)
    S("phase", cid, "retro", show=False)
    write(f"specmaker/changes/{cid}/retro.md", f"# Retro: {cid}\n\n- Nothing to carry forward.\n")
    S("archive", cid, show=show_archive)
    commit(f"archive {cid}")


def replay(work: Path) -> str:
    """Run the whole story in `work` (created fresh) and return the transcript of the shown commands."""
    R.w, R.log = work, []
    R.env = dict(os.environ, PATH=f"{work}/.bin:" + os.environ["PATH"])
    # ---------------------------------------------------------------- setup: Acme Notes after walkthrough 1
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
                  .replace("- SESS: identity/session\n", "- SESS: identity/session\n- NOTE: notes/storage\n- SRCH: notes/search\n"))
    commit("archive idle-session-timeout")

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
