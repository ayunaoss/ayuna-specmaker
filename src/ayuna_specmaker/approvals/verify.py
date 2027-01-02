"""Do the decisions of a change hold? Every statement is signed and in its place, what it covers is unchanged, and
change.json says nothing that no statement holds (design 6.3)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

from ..model.building import load_record
from ..model.design_files import design_digests, lock_drift
from ..model.ledger import accepted_as, agreed_entries, agreement, entries, ledger_prefix
from ..model.record import WHERE, answer_digest, record_file
from ..model.shown import FILE, file_digest, read_replaced
from ..model.workspace import Change
from ..reopening import outdated
from ..requests import OUTCOME_STATUS
from ..sizing import MAX_AMENDMENTS
from ..util import Report, read, sha256
from .signature import sig_file, verify_signature
from .signers import signers_file
from .statement import NAME_RE, Link, Statement, chain, covered_by_sprint, root_commits

Said = list[tuple[Link, Statement]]


def check_approvals(c: Change, require_signed: bool = False, require_hardware: bool = False) -> Report:
    rep = Report()
    links = chain(c)
    said = _check_chain(c, links, rep, require_signed, require_hardware)
    ok = [(x, s) for x, s in said if s.verdict == "approved"]
    for x, s in said:
        _check_covered(c, x, s, rep)
    _check_design(c, ok, rep)
    _check_point(c, ok, rep)
    _check_sprints(c, ok, rep)
    _check_requests(c, ok, rep)
    _check_amendments(c, said, rep)
    _check_rest(c, ok, rep)
    return rep


def _check_chain(c: Change, links: list[Link], rep: Report, require_signed: bool, require_hardware: bool) -> Said:
    about = About(c.id, c.state["change_uid"], root_commits(c.ws), c.state["mode"] == "signed" or require_signed)
    out = check_chain(c.dir, about, links, rep, require_hardware)
    for x, s in out:
        if s.linked and s.linked.project != c.ws.name:
            rep.err("approvals", f"{x.name}: it was signed in the project '{s.linked.project}', and this is '{c.ws.name}'")
        elif c.ws.linked and not s.linked:
            rep.err("approvals", f"{x.name}: it doesn't say which state of the design it builds")
    return out


class About(NamedTuple):
    """What the statements in a folder must be about."""

    change: str
    uid: str
    roots: set[str]                     # the repositories that they may come from
    signed: bool                        # must all be signed?


def check_chain(change: Path, about: About, links: list[Link], rep: Report, require_hardware: bool) -> Said:
    """The statements that hold: numbered without gaps, linked, about this change, and signed by the person they name."""
    known = {x.file for x in links} | {sig_file(x.file) for x in links}
    folder = change / "approvals"
    for f in sorted(folder.iterdir()) if folder.is_dir() else []:
        if f not in known:
            rep.err("approvals", f"unexpected file {f.relative_to(change).as_posix()}")
    signers = signers_file()
    if signers is None and any(x.signed for x in links):
        rep.err("approvals", "can't check the signatures: there is no list of approvers (see `approvers check`)")
        return []
    out: Said = []
    prev, roots, loosened, any_signed = None, about.roots, False, False
    for k, x in enumerate(links, 1):
        s, problems = x.said, [x.problem] if x.problem else []
        if s:
            problems += [f"its {what} is wrong" for what, bad in (
                ("number", s.seq != x.seq), ("link to the previous statement", s.prev != prev),
                ("name", NAME_RE.fullmatch(x.file.name)[2] != s.action),        # type: ignore[index]
                ("change", (s.change, s.change_uid) != (about.change, about.uid)),
                ("repository", bool(roots) and s.repo not in roots)) if bad]
            if s.settings.mode == "signed" or x.signed:
                any_signed = True
                holds, msg = verify_signature(x.file, s.by, signers) if signers else (False, "")
                if not holds:
                    problems.append(f"its signature doesn't verify ({msg})")
                key = m[1] if (m := re.search(r"with (\S+) key", msg)) else ""
                if holds and require_hardware and not key.upper().endswith("-SK"):
                    problems.append(f"it is signed with a {key or 'unknown'} key, not one that is hardware-backed (sk)")
            elif about.signed or (any_signed and not loosened):
                problems.append("it is not signed")
            loosened |= s.action == "mode" and s.verdict == "approved"
        if x.seq != k:
            problems.append(f"statements are numbered without gaps, and {k:03d} is missing")
        for p in problems:
            rep.err("approvals", f"{x.name}: {p}")
        if s and not problems:
            out.append((x, s))
        prev = x.sha
    return out


def _check_covered(c: Change, x: Link, s: Statement, rep: Report) -> None:
    """Evidence never changes after an approval. New evidence has a name of its own. A rejection freezes nothing."""
    for name, was in s.files.items() if s.verdict == "approved" else ():
        f = c.p(name)
        if not f.is_file() or sha256(f) != was:
            rep.err("approvals", f"{name} was {'changed' if f.is_file() else 'deleted'} after {x.name}, which covers it: "
                    f"restore it from Git")
    if s.ledger and ledger_prefix(c, s.ledger.size) != s.ledger.sha256:
        rep.err("approvals", f"ledger.md was edited above what {x.name} covers; it may only grow: restore it from Git")


def _differs(rep: Report, what: str, source: str, pairs: dict[str, tuple[object, object]]) -> None:
    if bad := [k for k, (copy, truth) in pairs.items() if copy != truth]:
        rep.err("change.json", f"{what} differs from {source} ({', '.join(bad)}); it was edited by hand")


def _check_design(c: Change, ok: Said, rep: Report) -> None:
    a, rounds = c.state["approval"], len(c.state["amendments"])
    designs = [(x, s) for x, s in ok if s.design]
    last, s = designs[-1] if designs else (None, None)
    _check_replaced(c, s, rep)
    if not a:
        if last and s and s.design and s.design.amendments == rounds:
            rep.err("change.json", f"the approval of the design is gone, but {last.name} holds it: restore it from Git")
        return
    if a["status"] == "agreed":
        text = agreed_entries(c).get(a["source"], "")
        if c.track != "lite":
            rep.err("change.json", "only a lite change is agreed in chat; this one needs a signed design")
        elif any(not _says_last(text, x) for x in agreement(c)[:1 if any(y.start for _, y in ok) else 2]):
            rep.err("change.json", "the agreement differs from its entry in the ledger (AGREED); it was edited by hand")
        elif last and s and s.design and s.design.amendments == rounds:
            rep.err("change.json", f"the design is approved by {last.name}, not only agreed; it was edited by hand")
        return
    if not (last and s and s.design) or a["source"] != last.name:
        rep.err("approvals", f"the design in force is not the one of the last statement ({last.name if last else 'there is none'})")
        return
    d = s.model_dump()
    _differs(rep, "the approval of the design", last.name, {
        **{k: (a[k], d["design"][k]) for k in ("lock", "base", "requirements", "plan", "row", "early", "rework", "items", "places")},
        "by": (a["by"], s.name), "at": (a["at"], s.at), "appetite": (a["appetite"], s.settings.appetite),
        "amendments": (rounds, s.design.amendments), "track": (c.track, s.settings.track), "kind": (c.kind, s.settings.kind),
        "skip_specs": (c.state["skip_specs"], s.settings.skip_specs)})


def _check_replaced(c: Change, s: Statement | None, rep: Report) -> None:
    """The text that the signed design took the place of: a drop puts it back, and what the change does is read from it."""
    want = s.design.replaced if s and s.design else None
    if file_digest(c) != want:
        rep.err(FILE, "isn't what the last signed design covers; only the script writes it: restore it from Git")
    elif want and c.state["approval"] and c.state["approval"]["status"] == "approved" and not lock_drift(c) and (r := read_replaced(c.dir)):
        signed = {(x.page, x.block.key): "" if x.block.change == "removed" else x.block.fingerprint for x in load_record(c).changes}
        if signed != {(w.page, w.key): w.put for w in r.blocks}:
            rep.err(FILE, "doesn't name the blocks of section 8: restore it from Git")


def _says_last(text: str, part: str) -> bool:
    """The script writes these parts last, after the user's words, which could hold the same text."""
    return part in text and text.rfind(part) == text.rfind(part.split()[0] + " ")


def _check_point(c: Change, ok: Said, rep: Report) -> None:
    """The starting point moves only with a statement. Before the first one, the agreement holds it."""
    for x, s in reversed(ok):
        if s.start:
            if c.state["point"] != s.start.model_dump():
                rep.err("change.json", f"the starting point differs from {x.name}; it was edited by hand")
            return


def _check_sprints(c: Change, ok: Said, rep: Report) -> None:
    now = (c.state["approval"] or {}).get("requirements")
    for n, st in c.state["sprints"].items():
        mine = [(x, s) for x, s in ok if s.sprint and str(s.sprint.n) == n]
        if st["status"] != "signed-off":
            continue
        if not mine or st["statement"] != mine[-1][0].name:
            rep.err("approvals", f"sprint {n} is marked as signed, and its last statement "
                    + (f"is {mine[-1][0].name}" if mine else "doesn't exist"))
            continue
        x, s = mine[-1]
        assert s.sprint
        _differs(rep, f"sprint {n}", x.name, {"run": (st["run"], s.sprint.run), "by": (st["by"], s.name),
                                             "at": (st["at"], s.at), "stories": (st["stories"], s.sprint.stories)})
        later = [y for y in ok if y[0].seq > x.seq]
        for y, other in later:
            if other.rewind and other.rewind.sprint is not None and other.rewind.sprint <= int(n):
                rep.err("approvals", f"sprint {n} was rewound by {y.name} after it was signed")
        covered = covered_by_sprint([y for _, y in ok], int(n))
        if now is not None and (moved := sorted(r for r, h in covered.items() if now.get(r) != h)):
            rep.err("approvals", f"{', '.join(moved)} changed after sprint {n}, which covers it, was signed: run that sprint again")
        if moved := outdated(c, [y for _, y in ok], int(n)):
            rep.err("approvals", f"{', '.join(moved)} changed after sprint {n}, which builds it, was signed: run that sprint again")


def _check_requests(c: Change, ok: Said, rep: Report) -> None:
    """The status of a request follows from its decision, and its decision from a statement."""
    decided = {cid: (x, s) for x, s in ok if s.request for cid in s.request.ids}
    amended = {cid: i for i, am in enumerate(c.state["amendments"]) for cid in am["requests"]}
    for cid in sorted(decided.keys() - c.state["requests"].keys()):
        rep.err("change.json", f"{cid} is gone, but {decided[cid][0].name} decided it: restore it from Git")
    for cid, r in sorted(c.state["requests"].items()):
        d, status = r.get("decision"), r["status"]
        if not d or cid not in decided:
            if d or status != "parked" or cid in decided:
                rep.err("requests", f"{cid} is '{status}', and no statement decides that")
            continue
        x, s = decided[cid]
        assert s.request
        _differs(rep, f"the decision on {cid}", x.name, {
            "outcome": (d["outcome"], s.request.outcome), "reason": (d["reason"], s.reason), "class": (d["cls"], s.request.cls),
            "before the approval": (d["pre_lock"], s.request.pre_lock), "by": (d["by"], s.name), "statement": (d["statement"], x.name)})
        want = {OUTCOME_STATUS[s.request.outcome]}
        if s.request.outcome == "amend":
            # an amendment starts only from an approved design, so every one but the last is approved
            done = cid in amended and (bool(c.state["approval"]) or amended[cid] < len(c.state["amendments"]) - 1)
            want = {"applied"} if s.request.pre_lock or done else {"applying"} if cid in amended else want
        if status not in want:
            rep.err("requests", f"{cid} is '{status}', which doesn't follow from its decision '{s.request.outcome}'")


def _check_amendments(c: Change, said: Said, rep: Report) -> None:
    """An amendment follows from a decided request, a rejection that calls the design wrong, or a permit."""
    by_name = {x.name: s for x, s in said}
    used: list[str] = []
    for i, am in enumerate(c.state["amendments"]):
        rights = [by_name[p] for p in am["permits"] if p in by_name and p not in used]
        used += am["permits"]
        rejected = any(s.verdict == "rejected" and s.wrong == "design" for s in rights)
        if not am["requests"] and not rejected:
            rep.err("approvals", f"amendment {i + 1} names no decided request and no rejection of the design")
        if i >= MAX_AMENDMENTS and not any(s.amendment == i and s.verdict == "approved" for s in rights):
            rep.err("approvals", f"amendment {i + 1} is over the limit of {MAX_AMENDMENTS}, and no statement allows it")


def _check_rest(c: Change, ok: Said, rep: Report) -> None:
    recorded = {r["statement"] for r in c.state["rewinds"]} | {(c.state["dropped"] or {}).get("statement")}
    ours = {x.name for x, s in ok if s.action in ("rewind", "drop")}
    for name in sorted(ours - recorded):
        rep.err("change.json", f"nothing in it follows from {name}: it was edited by hand")
    for name in sorted(x for x in recorded - ours if x):
        rep.err("approvals", f"change.json names {name}, which is no valid statement")
    said = {x.name: s for x, s in ok}
    for what, kept in [("drop", c.state["dropped"]), *(("rewind", r) for r in c.state["rewinds"])]:
        s = said.get(kept["statement"]) if kept else None
        if s and ((kept["by"], kept["at"]) != (s.name, s.at) or kept.get("reason", s.reason) != s.reason):
            rep.err("change.json", f"its {what} doesn't say what {kept['statement']} says: it was edited by hand")
    answers = [(x, s.sprint.answer) for x, s in ok if s.sprint and s.sprint.answer]
    f = record_file(c)
    if answers and c.state["sprints"].get("1", {}).get("status") == "signed-off" and f.is_file() and answer_digest(read(f)) != answers[-1][1]:
        rep.err("record", f"its Answer differs from what {answers[-1][0].name} covers: restore it from Git")
    noted = "\n".join(text for _, kind, _, text in entries(c) if kind == "accepted")
    for f, content in c.state["accepted_code"].items():
        if not re.search(rf"[\[,] ?{re.escape(accepted_as(f, content))}[\],]", noted):
            rep.err("change.json", f"says that a person accepted {f} without a signature, and the ledger doesn't: it was edited by hand")
    for x, s in ok:
        if s.record and design_digests(c).get(WHERE) != s.record:
            rep.err("record", f"differs from what {x.name} covers: restore it from Git")
    if c.state["mode"] == "unsigned" and ok and ok[0][0].signed and not any(s.action == "mode" for _, s in ok):
        rep.err("change.json", "the mode was loosened to unsigned without a signed statement")
