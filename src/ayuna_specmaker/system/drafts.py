"""Signed interface files: a change drafts them in its folder under contracts/<component>/, and its signature copies them
to docs/design/<component>/contracts/ (design 3.7). Each belongs to a contract of the component, by its name."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ..model.blocks import CONTRACTS, Page
from ..model.building import before
from ..model.workspace import Change
from ..util import Report, read
from .map import SystemMap
from .order import components

HOW = "contracts/<component>/<contract>.<ending>, or a folder contracts/<component>/<contract>/"


def draft_files(folder: Path) -> dict[str, Path]:
    """'lib-a/api.yaml' -> the file, for everything in the contracts folder of a change."""
    return {f.relative_to(folder).as_posix(): f for f in sorted(folder.rglob("*")) if f.is_file()} if folder.is_dir() else {}


def contract_of(path: str) -> tuple[str, str]:
    """(component, contract) of 'lib-a/api.yaml' or 'lib-a/events/created.json'. ("", "") when it is in no folder."""
    parts = path.split("/")
    return (parts[0], parts[1].split(".")[0]) if len(parts) > 1 else ("", "")


def check_drafts(change: Change, m: SystemMap | None) -> Report:
    rep = Report()
    for path, f in draft_files(change.p(CONTRACTS)).items():
        where, (name, contract) = f"{CONTRACTS}/{path}", contract_of(path)
        comp = m.comps.get(name) if m else None
        if not comp:
            rep.err(where, (f"'{name}' is no component" if name else "belongs to no component") + f": a draft is {HOW}")
        elif contract not in dict(comp.contracts):
            rep.err(where, f"'{name}' has no contract named '{contract}': list it under Contracts in its block, or name the draft after one")
        try:
            read(f)
        except UnicodeDecodeError:
            rep.err(where, "is not UTF-8 text, so nobody can review it")
    if m and change.kind == "design":       # others build against it before there is any code
        drafted, old = {contract_of(path) for path in draft_files(change.p(CONTRACTS))}, components(before(change).pages)
        for comp in m.comps.values():
            for n, path in comp.contracts:
                if (comp.name, n) not in drafted and not (comp.name in old and n in dict(old[comp.name].contracts)) and not (change.ws.project / path).is_file():
                    rep.err(f"{CONTRACTS}/", f"the new contract '{comp.name}/{n}' has no draft, so nobody could build against it: write {CONTRACTS}/{comp.name}/{n}.<ending>")
    return rep


def replaced(change: Change) -> set[str]:
    """'lib-a/api' for each contract whose files the drafts of this change replace with something else: the signed ones, or what the code has of one that
    was never signed."""
    drafts = {path: f.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") for path, f in draft_files(change.p(CONTRACTS)).items()}
    signed = {path.replace(f"/{CONTRACTS}/", "/", 1): text.replace("\r\n", "\n") for path, text in before(change).files.items()} if drafts else {}
    def of(files: Mapping[str, str], key: tuple[str, str]) -> dict[str, str]:
        return {path: text for path, text in files.items() if contract_of(path) == key}
    known = {(c.name, n): path for c in components(before(change).pages).values() for n, path in c.contracts} if drafts else {}
    def as_in_code(key: tuple[str, str]) -> bool:
        f, mine = change.ws.project / known[key], of(drafts, key)
        return f.is_file() and len(mine) == 1 and f.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") == next(iter(mine.values()))
    unsigned = {key for key in {contract_of(path) for path in drafts} & known.keys() - {contract_of(path) for path in signed} if not as_in_code(key)}
    return {"/".join(key) for key in unsigned} | {"/".join(key) for key in {contract_of(path) for path in drafts} & {contract_of(path) for path in signed} if of(drafts, key) != of(signed, key)}


def files_after(files: Mapping[str, str], pages: Mapping[str, Page], folder: Path | None) -> dict[str, str]:
    """The signed files after a change, with the pages as they are then: its drafts replace their contracts as a whole, and a contract that no
    component lists any more goes."""
    names = {(c.name, n) for c in components(pages).values() for n, _ in c.contracts}
    drafts = {path: f for path, f in draft_files(folder).items() if contract_of(path) in names} if folder else {}
    new = {contract_of(path) for path in drafts}
    out = dict(files)
    for path in files:
        name, _, inside = path.partition(f"/{CONTRACTS}/")
        of = contract_of(f"{name}/{inside}")
        if of not in names or of in new:
            del out[path]
    for path, f in drafts.items():
        name, _, inside = path.partition("/")
        out[f"{name}/{CONTRACTS}/{inside}"] = read(f)
    return out
