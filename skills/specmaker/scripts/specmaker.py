#!/usr/bin/env python3
"""specmaker - deterministic helper for the Ayuna specmaker skills.

The skills hold the judgement (conversation, drafting, review). The code in
specmaker_core/ holds the rules that must not depend on a model: phase gates,
artifact lint, the accreditation lock, traceability, quality gates, signed
human decisions and the spec merge.

Standard library only. Python >= 3.8. Run `specmaker.py -h` for commands.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not (HERE / "specmaker_core" / "cli.py").is_file():
    sys.exit(f"specmaker: cannot load specmaker_core next to {Path(__file__).name}; "
             f"reinstall the whole specmaker skill folder")
sys.dont_write_bytecode = True   # never leave __pycache__ inside an installed skill folder
sys.path.insert(0, str(HERE))

from specmaker_core.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
