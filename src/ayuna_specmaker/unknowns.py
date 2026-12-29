"""The unknowns register: what a design does not know yet, and how each unknown gets settled.

It is a table in section 4 of the record. A change on the full track must keep one; on the lite track, one that is
present is checked."""

from __future__ import annotations

import re
from pathlib import Path

from .markdown import sections, strip_comments
from .model.attempts import attempts, newest
from .model.record import WHERE, load_record
from .model.workspace import Change
from .rows import plan_now
from .util import Report, find_section, has_content, read

CLASSES = ("resolve", "probe", "spike", "assume")
UID_RE = re.compile(r"^U\d{1,3}$")
CLASS_HELP = ("resolve (answer it now from code, docs or people), probe (a time-boxed experiment before "
              "accreditation), spike (real work: a change of kind spike comes first, and this feature needs it) or "
              "assume (accept it, with a tripwire that shows when it is wrong)")


class Unknown:
    def __init__(self, uid: str, question: str, affects: str, cls: str, answer: str, line: int) -> None:
        self.id = uid
        self.question = question
        self.affects = affects
        self.cls = cls
        self.answer = answer
        self.line = line


NONE_RE = re.compile(r"^\s*None\s*[-:\u2013\u2014]\s*\S", re.MULTILINE)
PIPE_RE = re.compile(r"(?<!\\)\|")


def parse_unknowns(body: str) -> list[Unknown]:
    """Rows of the first table in the section whose header has an 'ID' first column and a 'Class' column."""
    rows: list[Unknown] = []
    header: list[str] | None = None
    for i, ln in enumerate(strip_comments(body).splitlines(), 1):
        st = ln.strip()
        if not st.startswith("|"):
            if header is not None and rows:
                break
            header = None
            continue
        cells = [x.strip().replace("\\|", "|") for x in PIPE_RE.split(st.strip().strip("|"))]
        if header is None:
            if cells and cells[0].lower() == "id" and any("class" in x.lower() for x in cells):
                header = [x.lower() for x in cells]
            continue
        if all(re.fullmatch(r":?-{2,}:?", x) for x in cells if x):
            continue

        def col(key: str, default: int, cells: list[str] = cells, header: list[str] = header) -> str:
            idx = next((k for k, h in enumerate(header) if key in h), default)
            return cells[idx].strip() if idx < len(cells) else ""
        cls = col("class", 3).strip("`* ").lower()
        rows.append(Unknown(cells[0].strip("`* "), col("unknown", 1), col("affects", 2), cls,
                            col("answer", 4), i))
    return rows


def probe_notes(c: Change, uid: str) -> list[Path]:
    d = c.p("probes")
    if not d.is_dir():
        return []
    return sorted(f for f in d.glob("*.md") if re.fullmatch(re.escape(uid) + r"(-[a-z0-9-]+)?\.md", f.name, re.IGNORECASE))


def note_answered(note: Path) -> bool:
    ans = find_section(sections(read(note), 2), "answer")
    return ans is not None and has_content(ans)


def check_unknowns(c: Change, strict: bool) -> Report:
    """Lint the register in section 4 of the record. strict: the design is about to be approved."""
    rep = Report()
    body = load_record(c).text(4)
    rows = parse_unknowns(body)
    if not rows:
        if c.track == "full" and not NONE_RE.search(strip_comments(body)):
            rep.err(WHERE, "section 4 lists no unknowns: add a '| ID | Unknown | Affects | Class | Answer, assumption "
                    "or tripwire |' table with rows, or write 'None - <why you are sure>'. Classes: " + CLASS_HELP)
        return rep
    seen = set()
    for u in rows:
        where = f"{WHERE} unknown {u.id or '(no id)'}"
        if not UID_RE.match(u.id):
            rep.err(where, "IDs are U1, U2, ...")
        elif u.id in seen:
            rep.err(where, "duplicate ID")
        seen.add(u.id)
        if not u.question:
            rep.err(where, "states no question")
        if not u.affects:
            rep.err(where, "'Affects' is empty: name the requirement IDs, decisions or design blocks that depend on it")
        if u.cls not in CLASSES:
            rep.err(where, f"class '{u.cls}' is not one of: " + CLASS_HELP)
            continue
        if not u.answer:
            what = {"resolve": "the answer", "probe": "the answer the probe found", "spike":
                    "the name of the spike and what it found", "assume":
                    "the assumption and its tripwire: what would show that it is wrong"}[u.cls]
            if strict:
                rep.err(where, f"needs {what}")
            else:
                rep.warn(where, f"no answer yet: settle it before accreditation ({what})")
        if strict and u.cls == "spike" and u.answer and not spikes_named(c, u):
            rep.err(where, "names no spike" + (" that is a feature of the roadmap" if c.kind == "roadmap" else " under 'Needs' in this feature's row of the "
                    "roadmap: start it with `new spike-<what> --kind spike`, and add it there and here"))
        elif strict and u.cls == "spike" and u.answer and c.kind != "roadmap" and not any(
                (a := newest(attempts(c.ws), x)) and a.state == "archived" for x in spikes_named(c, u)):
            rep.err(where, f"waits for {', '.join(spikes_named(c, u))}, which isn't archived yet: this design stays a draft until then")
        if strict and u.cls == "probe":
            notes = probe_notes(c, u.id)
            if not notes:
                rep.err(where, f"class probe needs a probe note: probes/{u.id}-<slug>.md with a '## Answer' section")
            for n in notes:
                if not note_answered(n):
                    rep.err(c.rel(n), "the probe has no answer yet ('## Answer' is missing or empty)")
    return rep


def spikes_named(c: Change, u: Unknown) -> list[str]:
    """The features that this unknown of class spike names, among those that the change needs."""
    rows = plan_now(c.ws).rows
    needs = rows if c.kind == "roadmap" else rows[c.feature].needs if c.feature in rows else ()
    return [x for x in needs if re.search(rf"(?<![\w-]){re.escape(x)}(?![\w-])", f"{u.question} {u.affects} {u.answer}")]


def design_unknowns(c: Change) -> list[Unknown]:
    """The register the design is accredited with."""
    return parse_unknowns(load_record(c).text(4))


def escaped_count(c: Change) -> int:
    f = c.p("ledger.md")
    return len(re.findall(r"^- \*\*L-\d+\*\* `ESCAPED`", read(f), re.MULTILINE)) if f.is_file() else 0


def unknowns_summary(c: Change) -> dict[str, object] | None:
    """Counts for `status` and the retro, or None when the change keeps no register and nothing escaped."""
    rows = design_unknowns(c)
    escaped = escaped_count(c)
    if not rows and not escaped:
        return None
    by_class = {k: sum(1 for u in rows if u.cls == k) for k in CLASSES}
    probes = [u for u in rows if u.cls == "probe"]
    return {"registered": len(rows), "by_class": by_class,
            "probes_answered": sum(1 for u in probes if u.answer and any(note_answered(n) for n in probe_notes(c, u.id))),
            "probes": len(probes), "escaped": escaped}
