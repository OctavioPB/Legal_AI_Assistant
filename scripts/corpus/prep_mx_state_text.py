"""Command line of the declared per-source preparation of a state's text (ADR-095, ADR-111).

    uv run python -I scripts/corpus/prep_mx_state_text.py <rule> <in.txt> <out.txt>

The rules live in `app/ingestion/prep_mx.py` (the reform watcher applies the same ones to a source
that declares them, ADR-111); see data/corpus/MANIFEST.md for which source uses which.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.ingestion.prep_mx import *  # noqa: F403
from app.ingestion.prep_mx import main

if __name__ == "__main__":
    sys.exit(main())
