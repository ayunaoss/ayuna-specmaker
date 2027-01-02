"""Contracts: the files a component exposes to others, their users and declared changes.

Any format: specmaker only knows the paths.
"""

from __future__ import annotations

import re

from ..markdown import scan
from ..model.building import load_record
from ..model.record import WHERE, decisions
from ..model.workspace import Change
from ..util import Report
from .delta import component_changes, effective_system, living_before
from .drafts import replaced
from .map import SystemMap, inside, path_problem

CONTRACT_DECL_RE = re.compile(r"[*_`]*([a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*)[*_`]*\s*:[*_`]*\s*(.*)")
CONTRACT_KIND_RE = re.compile(r"^[*_`]*(compatible|breaking)[*_`]*(?![\w-])(.*)$", re.IGNORECASE)
DECISION_REF_RE = re.compile(r"\(\s*(D\d+)\s*\)")


def contract_paths(m: SystemMap | None) -> dict[str, str]:
    """'<component>/<contract>' -> path."""
    return {f"{c.name}/{n}": cp for c in m.comps.values() for n, cp in c.contracts} if m else {}


def contract_users(m: SystemMap, key: str) -> list[str]:
    """Components that use a contract: those listing it under Uses, and those that depend on its owner."""
    owner = key.split("/")[0]
    out = {c.name for c in m.comps.values() if key in c.uses or owner in c.depends}
    return sorted(out - {owner})


def contracts_in(files: list[str], *maps: SystemMap | None) -> set:
    """Contracts with a file among `files` (a file inside a contract folder counts)."""
    out = set()
    for m in maps:
        for key, cp in contract_paths(m).items():
            if not path_problem(cp) and any(inside(f, cp) for f in files):
                out.add(key)
    return out


def contract_decls(change: Change, known: set) -> tuple[dict[str, tuple[str, str | None]], Report]:
    """Declarations under Contracts in section 7 of the record: '- <component>/<contract>: compatible' or
    '- <component>/<contract>: breaking (D3)'. Returns key -> (kind, decision or None).
    A bullet that names no known contract and no kind is ordinary prose and is ignored."""
    rep = Report()
    out: dict[str, tuple[str, str | None]] = {}
    for x in scan(load_record(change).field(7, "contracts") or ""):
        m = CONTRACT_DECL_RE.fullmatch(x.shape.entry)
        if not m:
            continue
        key, rest = m.group(1), m.group(2)
        k = CONTRACT_KIND_RE.match(rest)
        if key not in known:
            if k:
                rep.err(WHERE, f"declares contract '{key}', which is in no component's Contracts")
            continue
        if not k:
            rep.err(WHERE, f"contract '{key}' must be declared 'compatible' or 'breaking (D<n>)'")
            continue
        if key in out:
            rep.err(WHERE, f"contract '{key}' is declared more than once")
        kind = k.group(1).lower()
        why = DECISION_REF_RE.search(k.group(2)) if kind == "breaking" else None
        out[key] = (kind, why.group(1) if why else None)
    return out, rep


def delta_contract_changes(change: Change, m: SystemMap) -> set:
    """Contracts of the master that the change moves or removes."""
    living_m = living_before(change)[0]
    if not living_m:
        return set()
    names = {b.key for b in component_changes(change)}
    before, after = contract_paths(living_m), contract_paths(m)
    return {k for k, cp in before.items() if k.split("/")[0] in names and after.get(k) != cp}


def change_contracts(change: Change) -> tuple[SystemMap | None, dict[str, tuple[str, str | None]], Report]:
    """(map after the change, contract declarations, report). No map: (None, {}, empty)."""
    m = effective_system(change)[0]
    if m is None:
        return None, {}, Report()
    known = set(contract_paths(m)) | set(contract_paths(living_before(change)[0]))
    decls, rep = contract_decls(change, known)
    return m, decls, rep


def check_contracts(change: Change, m: SystemMap) -> Report:
    """Design rules: declarations name contracts, a breaking one names a decision of this change, and every
    contract that the change moves or removes is declared."""
    _, decls, rep = change_contracts(change)
    if change.kind == "build":          # the designs that it builds declared them, and name their decisions
        return rep
    known = {d.id for d in decisions(load_record(change))}
    for key, (kind, why) in sorted(decls.items()):
        if kind == "breaking" and not why:
            rep.err(WHERE, f"breaking contract '{key}' needs its decision: 'breaking (D<n>)'")
        elif kind == "breaking" and why not in known:
            rep.err(WHERE, f"breaking contract '{key}' names {why}, which is no decision in section 6")
    for key in sorted(delta_contract_changes(change, m) - set(decls)):
        rep.err(WHERE, f"section 8 moves or removes contract '{key}': declare it under Contracts in "
                f"section 7 as '- {key}: compatible' or 'breaking (D<n>)'")
    for key in sorted(replaced(change) & set(contract_paths(m)) - set(decls)):
        rep.err(WHERE, f"the draft in contracts/ changes the signed contract '{key}': declare it under Contracts in "
                f"section 7 as '- {key}: compatible' or 'breaking (D<n>)'")
    return rep


def undeclared_contracts(change: Change, files: list[str]) -> list[str]:
    """Existing contracts that `files` touch and the record does not declare. A contract this
    change adds has no users yet, so it needs no declaration."""
    living_m = living_before(change)[0]
    if living_m is None:
        return []
    _, decls, _ = change_contracts(change)
    return sorted(contracts_in(files, living_m) - set(decls))


def breaking_users(change: Change) -> dict[str, list[str]]:
    """Breaking contract -> components that use it and remain after the change (they must be updated
    in this change)."""
    m, decls, _ = change_contracts(change)
    if m is None:
        return {}
    living_m = living_before(change)[0]
    out = {}
    for key, (kind, _) in decls.items():
        if kind != "breaking":
            continue
        users = set(contract_users(m, key))
        if living_m:
            users |= set(contract_users(living_m, key))
        out[key] = sorted((users & set(m.comps)) - {key.split("/")[0]})
    return out
