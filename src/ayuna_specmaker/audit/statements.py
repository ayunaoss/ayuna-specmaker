"""Statements against Git and the list of approvers: keys that ended, and decisions nobody signed (design 6.2, 6.4)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from collections.abc import Iterator

from ..approvals.mode import project_mode
from ..approvals.signature import verify_signature
from ..approvals.signers import Approver, parse_signers, signers_file
from ..approvals.statement import Link, Statement, chain
from ..model.workspace import Change
from ..util import Report, today
from .project import Project, mode_at

KEY_RE = re.compile(r"with (\S+) key SHA256:(\S+)")


def key_print(key: str) -> str:
    """The fingerprint of a public key, as ssh-keygen names it."""
    try:
        return base64.b64encode(hashlib.sha256(base64.b64decode(key)).digest()).decode().rstrip("=")
    except binascii.Error:
        return ""


def signed_with(x: Link) -> tuple[str, Approver | None]:
    """(kind of key, the approver's entry in the list) of a statement whose signature holds."""
    signers = signers_file()
    if not (x.said and x.signed and signers):
        return "", None
    holds, msg = verify_signature(x.file, x.said.by, signers)
    m = KEY_RE.search(msg)
    if not (holds and m):
        return "", None
    mine = [a for a in parse_signers(signers) if a.id == x.said.by and key_print(a.key) == m[2]]
    return m[1], mine[0] if mine else None


def about(s: Statement) -> list[tuple]:
    """What an approval settles. The latest one about the same thing counts."""
    if s.request:
        return [("request", cid) for cid in s.request.ids]
    return [(s.action, s.sprint.n if s.sprint else s.amendment)]


def latest_names(c: Change) -> dict[tuple, str]:
    return {k: x.name for x in chain(c) if x.said and x.said.verdict == "approved" for k in about(x.said)}


def check_statements(p: Project, c: Change, rep: Report, allow_unsigned: bool, base: bool) -> None:
    """`base`: a pull request answers only for statements that aren't on main yet."""
    last = latest_names(c)
    for x, s in _said(c):
        name, here = f"{c.id}/{x.name}", p.arrival(x)
        if x.signed:
            who = signed_with(x)[1]
            if not who or not who.ended or (here.date < who.ended if here else today() < who.ended):
                continue
            text = f"was signed with a key of {s.name} that ended on {who.ended}, and it was not on main before that day"
            if s.verdict == "approved" and any(last[k] == x.name for k in about(s)) and not (base and here):
                rep.err(name, f"{text}: the same is asked and signed again with a valid key")
            else:
                rep.warn(name, text)
        elif s.settings.mode == "unsigned":
            said = f"{s.action} {s.verdict} by {s.name or '?'} is unsigned, so nothing proves who decided"
            if allow_unsigned:
                rep.warn(name, said)
            elif here and project_mode(p.ws) == "signed" and mode_at(p, here.commit) == "unsigned":
                rep.warn(name, f"{said}; it reached main before the project switched to signed decisions")
            elif not (base and here):
                rep.err(name, f"not verifiable: {said}")
            else:
                rep.warn(name, said)


def _said(c: Change) -> Iterator[tuple[Link, Statement]]:
    return ((x, x.said) for x in chain(c) if x.said)
