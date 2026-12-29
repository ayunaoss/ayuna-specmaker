"""No rule was lost in the move to one skill (design 11.3). `moved_rules.tsv` lists every sentence, bullet and table row of
the old skills, references, personas, templates and `docs/design.md` (IDs by file), every message of the old script checks (CODE)
and every field of a record (FIELD, design 3.6), with its new place or the decision that removed it.

The old texts are in Git: `git show c3e2ae3:<old place>`.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import ast
import re
import unittest
from collections import Counter
from functools import cache
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROWS = [ln.split("\t") for ln in (REPO / "tests/moved_rules.tsv").read_text(encoding="utf-8").splitlines()[1:]]
FATES = {"kept": "in a text for the agent", "script": "a check or a step of the script", "removed": "by a decision",
         "text": "no rule: an introduction, a pointer or an example", "open": "for the user to decide"}


@cache
def texts(where: str) -> tuple[str, ...]:
    """What a file says, without its line breaks. A message in code may be split over lines, so each string counts too."""
    text = (REPO / where).read_text(encoding="utf-8")
    parts = [x.value for x in ast.walk(ast.parse(text)) if isinstance(x, ast.Constant) and isinstance(x.value, str)] if where.endswith(".py") else []
    return tuple(" ".join(x.split()) for x in (text, *parts))


class MovedRules(unittest.TestCase):
    def test_every_rule_has_one_row_and_a_fate(self) -> None:
        self.assertEqual([x for x, n in Counter(r[0] for r in ROWS).items() if n > 1], [])
        self.assertEqual([r for r in ROWS if len(r) != 6 or r[2] not in FATES], [])
        groups: dict[str, list[int]] = {}
        for r in ROWS:
            name, _, n = r[0].rpartition("-")
            groups.setdefault(name, []).append(int(n))
        self.assertEqual({k: v for k, v in groups.items() if k != "FIELD" and sorted(v) != list(range(1, len(v) + 1))}, {}, "a row is missing")

    def test_what_was_kept_is_where_the_list_says(self) -> None:
        gone = []
        for rid, _, fate, where, proof, _ in ROWS:
            if fate not in ("kept", "script"):
                continue
            self.assertTrue(proof, rid)
            self.assertEqual(fate == "script", where.endswith(".py"), rid)
            if not (REPO / where).is_file() or not any(proof in t for t in texts(where)):
                gone.append(f"{rid}: {where}: {proof}")
        self.assertEqual(gone, [], "a rule isn't there any more: point its row to the new place, or to the decision that removed it")

    def test_what_was_removed_names_a_decision(self) -> None:
        design = (REPO / "docs/design-1.0.md").read_text(encoding="utf-8")
        for rid, _, fate, _, proof, _ in ROWS:
            if fate == "removed":
                m = re.match(r"([DNX]\d+|\d+\.\d+)\b", proof)
                self.assertTrue(m and (f"| {m[1]} |" in design or f"### {m[1]} " in design), f"{rid}: {proof}")
        self.assertEqual([r[0] for r in ROWS if r[2] == "open"], [])

    def test_every_field_of_a_record_is_listed(self) -> None:
        design = (REPO / "docs/design-1.0.md").read_text(encoding="utf-8")
        rows = dict(re.findall(r"(?m)^\| (\d)\. [^|]+\| [^|]+\| (.+) \|$", design[design.index("**A record has eight sections.**"):]))
        self.assertEqual(sorted(rows), list("12345678"))
        for n, holds in rows.items():
            for r in (r for r in ROWS if r[0].startswith(f"FIELD-{n}")):
                self.assertIn(r[5].lower(), holds.lower(), r[0])
                holds = re.sub(re.escape(r[5]), "", holds, count=1, flags=re.IGNORECASE)
            left = re.sub(r"such as `[^`]*`", "", holds)
            self.assertNotRegex(left, r"[A-Za-z]{3}", f"section {n}: the list lacks a field")


if __name__ == "__main__":
    unittest.main()
