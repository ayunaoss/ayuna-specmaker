"""The ledger: what was decided and what happened, one entry after another. It only grows."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from typing import NamedTuple

from ..util import digest, read
from .workspace import Change

# decision: a design or process choice. contested / escalated / declined / condition: the outcome of a
# review finding (--ref <report>#G<n>). kept: what the user keeps although a reviewer challenged it. answer: an answered reviewer question. escaped: an unknown found after
# the design was approved that its register did not list (counted by `status` and the retro). fix: the user decided on a correction, of a
# finding or of an item of the design that only they may change (design 5.1).
KINDS = ["decision", "fix", "contested", "escalated", "declined", "condition", "kept", "question", "answer", "deviation", "note", "escaped"]
FINDING_KINDS = ("contested", "escalated", "declined", "condition", "kept")
# written only by the script: `confirmed`, `agreed`, `accepted`, `attempt`, `stop`, `resumed` (with what the user said), `returned` (a report with a finding that says too little),
# `round` (the user allowed one more round of review), `restart` (the user sent the design back, and the rounds are counted anew)

ENTRY_RE = re.compile(r"^- \*\*(L-\d+)\*\* `([A-Z]+)` (\S+) \[\w+\](?: \(re: ([^)]*)\))?: (.*)$", re.MULTILINE)
REF_RE = re.compile(r"(?<![\w-])(?:accredit-)?(r\d+-[a-z0-9-]+?)(?:\.md)?#(G\d+)", re.IGNORECASE)


def entries(c: Change) -> list[tuple[str, str, str, str]]:
    """(L-NNN, kind, what it is about, text)."""
    f = c.p("ledger.md")
    return [(m[1], m[2].lower(), m[4] or "", m[5]) for m in ENTRY_RE.finditer(read(f))] if f.is_file() else []


def words_of(c: Change, lid: str) -> str:
    """What an entry says without the marks that the script put around it."""
    return next((re.sub(r"^(?:\[[^\]]*\]\s*)+|(?:\s*\[(?:covers|start|early code) [^\]]*\])+$", "", text) for x, _, _, text in entries(c) if x == lid), "none are there")


def stops(c: Change, stories: Iterable[str]) -> list[tuple[str, str, str]]:
    """(entry, what happened, text) for work that was stopped, and for what was said when it went on."""
    at = {*stories, "gates", "verifier"}
    return [(lid, {"stop": "stopped", "resumed": "went on, as written down"}[kind], text) for lid, kind, ref, text in entries(c) if kind in ("stop", "resumed") and ref in at]


def finding_outcomes(c: Change) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """(report file, G<n>) -> [(ledger entry, kind)], from references like '(re: accredit-r1-critic#G2)'."""
    out: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for lid, kind, ref, _ in entries(c):
        for m in REF_RE.finditer(ref):
            out.setdefault((f"accredit-{m[1].lower()}.md", m[2].upper()), []).append((lid, kind))
    return out


def conditions(c: Change) -> list[str]:
    """Entries that carry a Blocker into the plan. Each must be named by a story."""
    return [lid for lid, kind, _, _ in entries(c) if kind == "condition"]


def kept(c: Change) -> list[str]:
    """What the user keeps against a challenge, with the reason. Reviewers don't raise it again."""
    return [f"{lid}: {text}" + (f" (re: {ref})" if ref else "") for lid, kind, ref, text in entries(c) if kind == "kept"]


def ledger_state(c: Change) -> dict | None:
    f = c.p("ledger.md")
    data = f.read_bytes() if f.is_file() else b""
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()} if data else None


def ledger_prefix(c: Change, size: int) -> str:
    f = c.p("ledger.md")
    data = f.read_bytes() if f.is_file() else b""
    return hashlib.sha256(data[:size]).hexdigest() if len(data) >= size else ""


def agreement(c: Change) -> tuple[str, str]:
    """What an AGREED entry covers, as it stands in the entry: a fingerprint of the design, and the starting point."""
    a, p = c.state["approval"], c.state["point"]
    covered = {k: a[k] for k in ("lock", "base", "requirements", "plan", "appetite", "row", "early")}
    where = "main" if p["on_main"] else "a branch"
    return f"[covers {digest(covered)[:16]}]", f"[start {p['commit']} on {where}]"


def accepted_as(path: str, content: dict | None) -> str:
    """How an ACCEPTED entry names a file that a person took without a signature."""
    path = path.replace("\r", "\\r").replace("\n", "\\n")        # an entry is one line
    return f"{path} {content['id'][:12] if content else 'deleted'}"


def agreed_entries(c: Change) -> dict[str, str]:
    return {lid: text for lid, kind, _, text in entries(c) if kind == "agreed"}


VERSION_RE = re.compile(r"\[version (\w+), round (\d+), (\d+) weaker; design and plan\]")
WEAKER_RE = re.compile(r' \[weaker ("(?:[^"\\]|\\.)*") because ("(?:[^"\\]|\\.)*")\]')


class Agreement(NamedTuple):
    """What the script wrote at the start of an AGREED entry, before anybody's own words."""

    version: str
    round: int
    weaker: dict[str, str]              # item -> why it was accepted


def agreement_text(version: str, round_: int, weaker: dict[str, str]) -> str:
    """Quoted, because a name and a reason can hold any character."""
    return f"[version {version}, round {round_}, {len(weaker)} weaker; design and plan]" + "".join(
        f" [weaker {json.dumps(k, ensure_ascii=False)} because {json.dumps(why, ensure_ascii=False)}]" for k, why in weaker.items())


def agreements(c: Change) -> list[Agreement]:
    out = []
    for text in agreed_entries(c).values():
        if m := VERSION_RE.match(text):
            weaker, at = {}, m.end()
            while len(weaker) < int(m[3]) and (w := WEAKER_RE.match(text, at)):
                weaker[json.loads(w[1])], at = json.loads(w[2]), w.end()
            out.append(Agreement(m[1], int(m[2]), weaker))
    return out
