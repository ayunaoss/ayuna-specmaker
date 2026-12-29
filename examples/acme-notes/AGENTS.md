<!-- specmaker:start -->
## Spec-driven workflow (specmaker)

This project uses Ayuna specmaker. Its workspace is `specmaker/`, and its design is in `docs/design/`.

- Run `specmaker next` at the start, after any break or summary of the conversation, and at each
  phase change. Load the `specmaker` skill before you answer questions about `specmaker/` or
  `docs/design/`, or change anything there.
- Before changing behaviour, check whether a page in `docs/design/areas/` covers it. If one does,
  the change goes through specmaker.
- Never edit `specmaker/changes/*/change.json` or `approvals/` by hand, and never run `specmaker sign`
  for a person.
- If you were started as a fresh-context reviewer with an instruction file, ignore this block and
  follow only that file.
<!-- specmaker:end -->
