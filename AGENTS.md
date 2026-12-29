# Working on specmaker

## Documentation is part of every change

**A change of the design or the implementation isn't finished until the documents say the same.** Update
them in the same change, never "later":

| You changed | Update |
|---|---|
| A decision, a rule or how something works | `docs/design.md` |
| A command, an option, a message or a file format | `docs/reference/`, with `commands.md` and `troubleshooting.md` |
| What a person sees, types or decides | `README.md`, `docs/index.md`, `docs/guide.md`, the walkthroughs and the use cases |
| What an agent must do | `src/ayuna_specmaker/guides/`, `skill/SKILL.md` and `templates/` there |
| Anything that the example project shows | `examples/acme-notes/` |

- Search all of these for the old behaviour before you call the work done.
- If no document needs a change, say so, and why.
- Write user documents for someone who is new: explain a word before you use it, say who types a command, and
  show what they will see. Show only output that a real run printed.
- `uv run pytest tests/test_docs_and_layout.py` checks links, commands, options and replayed output. It can't tell
  whether a text is still true, so read the pages too.
