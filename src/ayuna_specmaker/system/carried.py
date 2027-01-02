"""The files in the code that carry a signed contract (design 4.9). The signed file counts: a copy must be the same, and the verifier compares one
that is generated or in another form."""

from __future__ import annotations

from typing import NamedTuple

from ..model.blocks import CONTRACTS
from ..model.shown import on_disk
from ..model.state import Places
from ..model.workspace import Change
from ..util import Report
from .delta import effective_system
from .drafts import contract_of
from .map import Carried
from .revisions import design_after


class Pair(NamedTuple):
    place: str
    key: str                            # lib-a/api
    signed: dict[str, str]              # file below the folder of the contracts -> its text
    here: Carried


def pairs(c: Change, built: Places) -> list[Pair]:
    """For the implementations in this project that the change builds."""
    m = effective_system(c)[0]
    files = on_disk(c.ws).files if c.kind == "build" else design_after(c).files
    out = []
    for p in m.named.values() if m else ():
        if p.project == c.ws.name and any(built.get(x, {}).get(p.name) for x in p.covers):
            for key, here in p.contracts.items():
                if signed := {f: text for f, text in files.items() if "/".join(contract_of(f.replace(f"/{CONTRACTS}/", "/", 1))) == key}:
                    out.append(Pair(p.name, key, signed, here))
    return out


def check_carried(c: Change, built: Places, last: bool) -> Report:
    """`last`: no later sprint can bring a copy up to date."""
    rep = Report()
    for x in pairs(c, built):
        wrong = [f for f, text in x.signed.items() if _text(c, _at(x, f)) != text.replace("\r\n", "\n")] if x.here.copy else []
        if wrong:
            (rep.err if last else rep.warn)("contracts", f"{', '.join(_at(x, f) for f in wrong)} isn't the signed contract '{x.key}': copy "
                f"{', '.join(_signed(c, f) for f in wrong)} there" + ("" if last else ", at the latest in the last sprint") + ". If it is generated or in another form, "
                f"the design says so: `{x.key}: {x.here.path} (generated)` in the implementation '{x.place}'")
    return rep


def for_the_verifier(c: Change, built: Places) -> list[str]:
    """'<signed file> -> <file here>' for each one that is no copy."""
    return [f"{_signed(c, f)} -> {x.here.path}" for x in pairs(c, built) if not x.here.copy for f in x.signed]


def _signed(c: Change, f: str) -> str:
    return (c.ws.design / f).relative_to(c.ws.project).as_posix()


def _at(x: Pair, f: str) -> str:
    """Where the copy of a signed file is: a contract is one file, or a folder of them."""
    inside = f.split(f"/{CONTRACTS}/", 1)[1].split("/")
    return "/".join([x.here.path, *inside[1:]])


def _text(c: Change, path: str) -> str | None:
    f = c.ws.project / path
    return f.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") if f.is_file() else None
