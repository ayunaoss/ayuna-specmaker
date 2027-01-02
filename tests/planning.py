"""Test support for the roadmap: its text, and changes that are planned in it. Not a test module."""

import re

from support import CHALLENGE, Project, commit, record, reviews, sign, write_sections

HEAD = "| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |\n|---|---|---|---|---|---|---|\n"
WHY = {1: ("> **TL;DR** One idea, several features.\n\n### Problem\nToo much for one change.\n\n### Users\nEveryone.\n\n### Goals\n- G1: it works.\n\n"
           "### Non-goals\n- NG1: nothing else.\n\n### Success measures\nIt is used.\n\n### Constraints and assumptions\nNone known.\n"),
       2: "None: nothing that exists changes.\n",
       4: "### Unknowns\nNone - all was read before.\n\n### Risks\nNone: small features.\n",
       5: "### Solution\nOne feature after the other.\n\n### Alternatives\nOne large change can't be reviewed.\n\n### Settled for propose\nNothing.\n"}


def row(name: str, needs: str = "", priority: str = "Must", risk: str = "Low", sprints: int = 1, gives: str = "") -> str:
    because = "Uses its result" if needs else ""
    return f"| {name} | {gives or 'Gives ' + name} | {priority} | {needs or 'none'} | {because} | {risk} | {sprints} |\n"


def milestone(name: str, *rows: str, goal: str = "it works") -> str:
    return f"\n## Milestone: {name}\n- Goal: {goal}\n\n{HEAD}{''.join(rows)}"


def roadmap(*milestones: str) -> str:
    return "# Roadmap\n" + "".join(milestones)


def plan(p: Project, text: str) -> None:
    p.write("docs/design/roadmap.md", text)


def set_row(p: Project, name: str, new: str) -> None:
    f = p.tmp / "docs/design/roadmap.md"
    f.write_text(re.sub(rf"(?m)^\| {re.escape(name)} \|.*\n", lambda _: new, f.read_text()))


def challenge(*names: str) -> str:
    table = CHALLENGE + "".join(f"| {x} | G1 | It is missing | None found in the code | Kept |\n" for x in names)
    return table + "\nContradictions: none\n"


def planned(p: Project, cid: str, text: str, archive: bool = True) -> None:
    """A `roadmap` change that signs this roadmap."""
    p.run("new", cid, "--kind", "roadmap")
    plan(p, text)
    names = re.findall(r"(?m)^\| ([a-z][a-z0-9-]*) \|", text)
    record(p, cid, base={**WHY, 3: challenge(*names)})
    reviews(p, cid)
    sign(p, "design", cid=cid)
    if archive:
        p.run("archive", cid)
        commit(p, "archived")


EXPERIMENT = ("### What is tried\nA made-up file of 2 GB.\n\n### Limit\n- Hours: 2\n- Money: 0\n\n### Version\nparser 3.2\n\n### Results\n"
              "| Result | What it means | Changes in the roadmap |\n|---|---|---|\n| streams | It holds | none |\n| loads | It needs memory | import |\n")
QUESTION = ("## 1. Why\n\n> **TL;DR** Does it stream?\n\n### Question\nDoes the parser stream files over 1 GB? The docs don't say.\n\n")
SPIKE_REST = ("## 3. Challenge\n\n| Requirement | Goal | Without it | Simpler or existing option checked | Outcome |\n|---|---|---|---|---|\n"
              "| The question | The import design | It is a guess | None found in the docs | Kept |\n\nContradictions: none\n\n"
              "## 4. Unknowns and risks\n\nNone: only the question itself.\n\n")


def spike(p: Project, cid: str = "spike-parser", experiment: str = EXPERIMENT) -> None:
    """A spike with its experiment agreed, in sprint 1."""
    p.run("new", cid, "--kind", "spike")
    f = p.record(cid)
    head = f.read_text().split("\n## ")[0].rstrip() + "\n\n"
    impact = "## 2. Impact\n\nThe design of import waits for it.\n\n"
    f.write_text(head + re.sub(r"> .*\n\n", "", QUESTION) + impact)
    p.run("impact", cid, "--confirm", "yes")
    f.write_text(head + QUESTION + impact + SPIKE_REST + "## Experiment\n\n" + experiment + "\n## Answer\n\nResult:\n")
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    p.run("phase", cid, "scrum")
    commit(p, "spike")
    p.run("phase", cid, "sprint", "--agreed", "yes")
    p.run("sprint-start", cid, "1")


def answered(p: Project, cid: str = "spike-parser", said: str = "streams") -> None:
    """The experiment is done and its answer written. Rows are up to the test, before `verify_sprint`."""
    f = p.record(cid)
    f.write_text(f.read_text().split("## Answer")[0] + f"## Answer\n\nResult: {said}\n\nMeasured 40 MB at 2 GB; run experiment/try.py again.\n")
    p.write(f"specmaker/changes/{cid}/experiment/try.py", "print('40 MB')\n")
    b = p.change(cid) / "backlog.md"
    b.write_text(b.read_text().replace("- [ ]", "- [x]"))
    p.write(f"specmaker/changes/{cid}/sprints/sprint-01.md", "# Sprint 1\n\n> **TL;DR** Answered.\n\n## Sprint Goal\nAnswer it.\n\n## Committed Stories\nS1\n\n"
            "## Deviations\nNone\n\n## Verification\n- repeated once\n- Manually verified scenarios: none\n"
            "- Known issues carried forward: none\n\n## Demo\nRun experiment/try.py.\n")


__all__ = ["answered", "challenge", "milestone", "plan", "planned", "roadmap", "row", "set_row", "spike", "write_sections"]
