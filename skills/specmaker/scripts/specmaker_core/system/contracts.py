"""Contracts: the files a component exposes to others, their users and declared changes.

Any format: specmaker only knows the paths.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from ..util import find_section, read, Report, sections, strip_comments
from ..workspace import Change
from .delta import effective_system
from .map import inside, living_system, parse_components, path_problem, SYSTEM_FILE, SystemMap


CONTRACT_DECL_RE = re.compile(r"^\s*[-*]\s+[*_`]*([a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*)[*_`]*\s*:[*_`]*\s*(.*?)\s*$")
CONTRACT_KIND_RE = re.compile(r"^[*_`]*(compatible|breaking)[*_`]*(?![\w-])(.*)$", re.I)
ADR_REF_RE = re.compile(r"\bADR[\s-]*(\d{4})\b", re.I)


def contract_paths(m: Optional[SystemMap]) -> Dict[str, str]:
    """'<component>/<contract>' -> path."""
    return {f"{c.name}/{n}": cp for c in m.comps.values() for n, cp in c.contracts} if m else {}


def contract_users(m: SystemMap, key: str) -> List[str]:
    """Components that use a contract: those listing it under Uses, and, for a library, its code dependents."""
    owner = key.split("/")[0]
    out = {c.name for c in m.comps.values() if key in c.uses}
    if owner in m.comps and m.comps[owner].kind == "library":
        out |= {c.name for c in m.comps.values() if owner in c.depends}
    return sorted(out - {owner})


def contracts_in(files: List[str], *maps: Optional[SystemMap]) -> set:
    """Contracts with a file among `files` (a file inside a contract folder counts)."""
    out = set()
    for m in maps:
        for key, cp in contract_paths(m).items():
            if not path_problem(cp) and any(inside(f, cp) for f in files):
                out.add(key)
    return out


def contract_decls(change: Change, known: set) -> Tuple[Dict[str, Tuple[str, Optional[str]]], Report]:
    """Declarations in lld.md's Interfaces section: '- <component>/<contract>: compatible' or
    '- <component>/<contract>: breaking (ADR NNNN)'. Returns key -> (kind, ADR number or None).
    A bullet that names no known contract and no kind is ordinary prose and is ignored."""
    rep = Report()
    out: Dict[str, Tuple[str, Optional[str]]] = {}
    f = change.p("lld.md")
    body = find_section(sections(read(f), 2), "interfaces") if f.is_file() else None
    for ln in strip_comments(body or "").splitlines():
        m = CONTRACT_DECL_RE.match(ln)
        if not m:
            continue
        key, rest = m.group(1), m.group(2)
        k = CONTRACT_KIND_RE.match(rest)
        if key not in known:
            if k:
                rep.err("lld.md", f"declares contract '{key}', which is in no component's Contracts")
            continue
        if not k:
            rep.err("lld.md", f"contract '{key}' must be declared 'compatible' or 'breaking (ADR NNNN)'")
            continue
        if key in out:
            rep.err("lld.md", f"contract '{key}' is declared more than once")
        kind = k.group(1).lower()
        adr = ADR_REF_RE.search(k.group(2)) if kind == "breaking" else None
        out[key] = (kind, adr.group(1) if adr else None)
    return out, rep


def delta_contract_changes(change: Change, m: SystemMap) -> set:
    """Living contracts the change's system delta moves or removes."""
    living_m = living_system(change.ws)[0]
    if not living_m or not change.p(SYSTEM_FILE).is_file():
        return set()
    names = {x.name for x in parse_components(read(change.p(SYSTEM_FILE)), delta=True)[0]}
    before, after = contract_paths(living_m), contract_paths(m)
    return {k for k, cp in before.items() if k.split("/")[0] in names and after.get(k) != cp}


def change_contracts(change: Change) -> Tuple[Optional[SystemMap], Dict[str, Tuple[str, Optional[str]]], Report]:
    """(map after the change, LLD contract declarations, report). No map: (None, {}, empty)."""
    m = effective_system(change)[0]
    if m is None:
        return None, {}, Report()
    known = set(contract_paths(m)) | set(contract_paths(living_system(change.ws)[0]))
    decls, rep = contract_decls(change, known)
    return m, decls, rep


def check_contracts(change: Change, m: SystemMap) -> Report:
    """Design rules: declarations name contracts, a breaking one names an ADR of this change, and every
    contract the system delta moves or removes is declared."""
    _, decls, rep = change_contracts(change)
    adrs = {f.name[:4] for f in change.adrs()}
    for key, (kind, adr) in sorted(decls.items()):
        if kind == "breaking" and not adr:
            rep.err("lld.md", f"breaking contract '{key}' needs its ADR: 'breaking (ADR NNNN)'")
        elif kind == "breaking" and adr not in adrs:
            rep.err("lld.md", f"breaking contract '{key}' names ADR {adr}, which is not in this change's adrs/")
    for key in sorted(delta_contract_changes(change, m) - set(decls)):
        rep.err("lld.md", f"the system delta moves or removes contract '{key}': declare it in the Interfaces "
                f"section as '- {key}: compatible' or 'breaking (ADR NNNN)'")
    return rep


def undeclared_contracts(change: Change, files: List[str]) -> List[str]:
    """Existing (living) contracts that `files` touch and lld.md does not declare. A contract this
    change adds has no users yet, so it needs no declaration."""
    living_m = living_system(change.ws)[0]
    if living_m is None:
        return []
    _, decls, _ = change_contracts(change)
    return sorted(contracts_in(files, living_m) - set(decls))


def breaking_users(change: Change) -> Dict[str, List[str]]:
    """Breaking contract -> components that use it and remain after the change (they must be updated
    in this change)."""
    m, decls, _ = change_contracts(change)
    if m is None:
        return {}
    living_m = living_system(change.ws)[0]
    out = {}
    for key, (kind, _) in decls.items():
        if kind != "breaking":
            continue
        users = set(contract_users(m, key))
        if living_m:
            users |= set(contract_users(living_m, key))
        out[key] = sorted((users & set(m.comps)) - {key.split("/")[0]})
    return out
