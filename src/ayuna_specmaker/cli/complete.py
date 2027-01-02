"""Command: complete, which records in the project of the design what another project has built (design 4.10)."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..git.states import NoComparison
from ..linked.complete import complete
from ..model.completions import FOLDER
from ..model.workspace import Workspace
from ..util import die, write_text


def cmd_complete(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if ws.linked:
        die(f"this runs in the project of the design, '{ws.design_project}': there, `specmaker complete --from <a checkout of this project>`")
    try:
        rep, texts, said = complete(ws, Path(a.source).expanduser().resolve())
    except NoComparison as e:
        die(f"the work can't be read: {e}")
    if not rep.ok:
        print(rep.render("the reported work") + "\nnothing was recorded")
        return 1
    for f, text in sorted(texts.items()):
        if text is None:
            f.unlink(missing_ok=True)
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        write_text(f, text) if FOLDER not in f.relative_to(ws.project).parts else f.write_bytes(text.encode("utf-8"))
    print("\n".join([*said, *(f"  WARN    {x}" for x in rep.warnings)]))
    if texts:
        tops = dict.fromkeys(f"{ws.folder}/{FOLDER}" if f.is_relative_to(ws.root) else "docs/design" if f.is_relative_to(ws.design) else f.relative_to(ws.project).as_posix() for f in texts)
        print(f"bring it to main with a pull request: `git add {' '.join(tops)}`")
    return 0
