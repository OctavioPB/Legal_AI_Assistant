"""ADR-111: does a source's declared preparation reproduce the stored version? Parses the stored
source file (data/corpus/raw/KEY.pdf) like the watcher does (Docling, then the source's `prep`),
and compares the normalized text's checksum with the document in use. Read-only.

    uv run python scripts/corpus/verify_prep.py KEY[=rule,rule] [...]

(rules override the registry's)
"""

import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from sqlalchemy import create_engine

from app.db.session import PUBLIC_CORPUS_TENANT_ID, tenant_transaction
from app.ingestion import pdf_text, prep_mx, word
from app.ingestion.corpus import BY_KEY
from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.parser import DoclingParser
from app.ingestion.watch import _current_doc
from app.settings import get_settings


def main(keys: list[str]) -> int:
    engine = create_engine(get_settings().ingestor_url())
    parser = DoclingParser()
    bad = 0
    for arg in keys:
        key, _, override = arg.partition("=")
        d = BY_KEY[key]
        rules = tuple(override.split(",")) if override else d.prep
        src = next(Path("data/corpus/raw").glob(f"{key}.*"))
        with tenant_transaction(engine, PUBLIC_CORPUS_TENANT_ID, allow_public=True) as conn:
            cur = _current_doc(conn, key)
        if src.suffix in (".doc", ".docx"):
            text = word.to_text(src)
        elif d.reader != "docling":  # ADR-123
            text = pdf_text.text_layer(src, d.reader.partition(":")[2])
        else:
            text = parser.parse(src).text
        if rules:
            text = prep_mx.apply(rules, text)
        sha = hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()
        same = cur is not None and sha == cur.checksum_sha256
        bad += not same
        print(f"{key:12s} {'SAME' if same else 'DIFFERENT'}  prep={list(rules)}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
