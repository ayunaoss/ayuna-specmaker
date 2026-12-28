"""The unknowns register: what a design does not know yet, and how each unknown gets settled.

A change created by this version of specmaker records `unknowns_register: true` in change.json. Only such a
change on the full track must keep a register; older changes, and lite changes without one, are not affected.
A register that is present is always checked."""

from __future__ import annotations

import re
from pathlib import Path

from .markdown import sections, strip_comments
from .specs import delta_req_ids, delta_scenarios
from .util import ID_RE, Report, find_section, has_content, read
from .workspace import Change

FLAG = "unknowns_register"
CLASSES = ("resolve", "probe", "spike", "assume")
UID_RE = re.compile(r"^U\d{1,3}$")
CLASS_HELP = ("resolve (answer it now from code, docs or people), probe (a time-boxed experiment before "
              "accreditation), spike (a spike story in the first sprint; dependent stories come after it) or "
              "assume (accept it, with a tripwire that shows when it is wrong)")


class Unknown:
    def __init__(self, uid: str, question: str, affects: str, cls: str, answer: str, line: int) -> None:
        self.id = uid
        self.question = question
        self.affects = affects
        self.cls = cls
        self.answer = answer
        self.line = line

    @property
    def requirements(self) -> list[str]:
        """Requirement IDs named under Affects (a scenario ID counts as its requirement)."""
        return sorted({m for m in re.findall(r"\b(" + ID_RE + r")(?:\.\d+)?\b", self.affects)})


def register_required(c: Change) -> bool:
    return bool(c.state.get(FLAG)) and c.track == "full"


def unknowns_section(text: str) -> str | None:
    return find_section(sections(text, 2), "unknowns")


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


def check_unknowns(c: Change, name: str, strict: bool) -> Report:
    """Lint the register in hld.md or lld.md. strict: the design is about to be accredited.

    Only a change created with the register (the change.json flag) gets errors. On an older change every
    finding is a warning, so a section that happens to look like a register never fails it."""
    rep = Report()
    f = c.p(name)
    if not f.is_file():
        return rep
    body = unknowns_section(read(f))
    required = register_required(c) and (name == "lld.md" or c.p("hld.md").is_file())
    fail = rep.err if c.state.get(FLAG) else rep.warn
    if body is None:
        if required:
            rep.err(name, "missing section 'Unknowns': list what the design does not know yet, each with a class: "
                    + CLASS_HELP + "; or write 'None - <reason>'")
        return rep
    rows = parse_unknowns(body)
    if name == "lld.md" and c.state.get(FLAG):
        rep.extend(carried_forward(c, rows, strict))
    # once the LLD keeps a register, it carries the HLD's rows: their answers belong there, not here
    carried = name == "hld.md" and c.p("lld.md").is_file() and unknowns_section(read(c.p("lld.md"))) is not None
    if not rows:
        if not NONE_RE.search(strip_comments(body)):
            (rep.err if required else rep.warn)(
                name, "section 'Unknowns' lists none: add a '| ID | Unknown | Affects | Class | Answer, assumption "
                      "or tripwire |' table with rows, or write 'None - <why you are sure>'")
        return rep
    known_reqs = set(delta_req_ids(c)) | {sid.rsplit(".", 1)[0] for sid in delta_scenarios(c)}
    seen = set()
    for u in rows:
        where = f"{name} unknown {u.id or '(no id)'}"
        if not UID_RE.match(u.id):
            fail(where, "IDs are U1, U2, ...")
        elif u.id in seen:
            fail(where, "duplicate ID")
        seen.add(u.id)
        if not u.question:
            fail(where, "states no question")
        if not u.affects:
            fail(where, "'Affects' is empty: name the requirement IDs, ADRs or design sections that depend on it")
        if u.cls not in CLASSES:
            fail(where, f"class '{u.cls}' is not one of: " + CLASS_HELP)
            continue
        if not u.answer:
            what = {"resolve": "the answer", "probe": "the answer the probe found", "spike":
                    "the working assumption and the fallback if the spike disproves it", "assume":
                    "the assumption and its tripwire: what would show that it is wrong"}[u.cls]
            if strict:
                fail(where, f"needs {what}")
            elif not carried:
                rep.warn(where, f"no answer yet: settle it before accreditation ({what})")
        if strict and name == "lld.md" and u.cls == "spike" and not c.state.get("skip_specs"):
            # the requirement IDs are what hold dependent stories behind the spike in the backlog
            if not u.requirements:
                fail(where, "a spike's 'Affects' must name the requirement IDs built on its assumption "
                            "(scrum holds their stories behind the spike)")
            for rid in u.requirements:
                if rid not in known_reqs:
                    fail(where, f"'Affects' names {rid}, which no delta spec of this change defines")
        if strict and u.cls == "probe":
            notes = probe_notes(c, u.id)
            if not notes:
                fail(where, f"class probe needs a probe note: probes/{u.id}-<slug>.md with a '## Answer' section")
            for n in notes:
                if not note_answered(n):
                    fail(c.rel(n), "the probe has no answer yet ('## Answer' is missing or empty)")
    return rep


def carried_forward(c: Change, lld_rows: list[Unknown], strict: bool) -> Report:
    """Every HLD unknown appears in the LLD register with the same ID: a settled row stays, with its answer."""
    rep = Report()
    if not c.p("hld.md").is_file():
        return rep
    body = unknowns_section(read(c.p("hld.md")))
    if body is None:
        return rep
    have = {u.id for u in lld_rows}
    for u in parse_unknowns(body):
        if UID_RE.match(u.id) and u.id not in have:
            (rep.err if strict else rep.warn)(
                "lld.md", f"unknown {u.id} from the HLD ({u.question[:60]}) is not in the LLD register: carry it "
                          f"forward with the same ID, with its answer if it is settled")
    return rep


def design_unknowns(c: Change) -> list[Unknown]:
    """The register the design is accredited with: the LLD's, else the HLD's."""
    for name in ("lld.md", "hld.md"):
        if c.p(name).is_file():
            body = unknowns_section(read(c.p(name)))
            if body is not None:
                return parse_unknowns(body)
    return []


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
