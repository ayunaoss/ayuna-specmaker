"""The guides and forms that `next` and `guide` print. They come from the package, so text and program always match."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from .markdown import scan
from .util import TEMPLATES, die, read

GUIDES = Path(__file__).resolve().parent / "guides"
FORMS = {"probe-template": "probe.md", "backlog-template": "backlog.md", "retro-template": "retro.md", "retro-lite-template": "retro-lite.md",
         "ci": "ci.sh"}


def topics() -> dict[str, list[str]]:
    """What `guide` can print, in groups."""
    names = {kind: sorted(f.stem for f in (GUIDES / kind).glob("*.md")) for kind in ("phases", "topics")}
    return {**names, "forms": list(FORMS)}


def guide(name: str) -> str:
    """The text of a guide or an empty form."""
    if name in FORMS:
        return read(TEMPLATES / FORMS[name])
    for kind in ("phases", "topics"):
        if name in topics()[kind]:
            return read(GUIDES / kind / f"{name}.md")
    die(f"there is no guide '{name}'.\n" + listing())


def listing() -> str:
    return "\n".join(f"{kind}: {', '.join(names)}" for kind, names in topics().items())


@cache
def rules_of(lens: str) -> tuple[int, ...]:
    """The numbers of the rules in the guide of a reviewer, which a finding names as `rule:<reviewer>-<n>`."""
    texts = [read(f) for f in (GUIDES / "reviewers" / f"{x}.md" for x in (lens, f"{lens}-spike")) if f.is_file()]
    return tuple(int(m[1]) for text in texts for x in scan(text) if not x.kind and (m := re.match(r"(\d+)\.\s", x.text)))
