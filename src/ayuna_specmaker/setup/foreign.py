"""What stands in docs/design/ before specmaker takes the folder over."""

from __future__ import annotations

from ..model.blocks import read_page
from ..model.header import read_head
from ..model.master import contract_files, page_files
from ..model.record import record_ids, record_path
from ..model.roadmap import ROADMAP_FILE
from ..model.workspace import Workspace
from ..util import read


def foreign_files(ws: Workspace) -> list[str]:
    """Files in docs/design/ that specmaker can't read. Hidden files don't count."""
    pages, out = page_files(ws), []
    for f in sorted(ws.design.rglob("*")):
        rel = f.relative_to(ws.design)
        if f.is_dir() or any(part.startswith(".") for part in rel.parts):
            continue
        path = rel.as_posix()
        try:
            read(f)
        except UnicodeDecodeError:
            out.append(f"{f.relative_to(ws.project).as_posix()}: is not UTF-8 text")
            continue
        if path in pages:
            odd = read_page(path, read(f))[1]
        elif path == ROADMAP_FILE or path in contract_files(ws):
            odd = []
        elif path.startswith("decisions/") and f.stem in record_ids(ws) and f == record_path(ws, f.stem):
            odd = [] if read_head(read(f))[1] else [(1, "its header is not as the script writes it")]
        else:
            odd = [(0, "no page or record of the master design")]
        if odd:
            out.append(f"{f.relative_to(ws.project).as_posix()}" + (f" line {odd[0][0]}" if odd[0][0] else "") + f": {odd[0][1]}")
    return out
