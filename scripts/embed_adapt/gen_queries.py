# ruff: noqa: E501  (one-off measurement script; long SQL and prompt lines kept whole)
"""ADR-046 step 2: one synthetic question per exported unit, written by the local drafting model.

The question is what a lawyer or a client would ask that THIS unit answers, without naming the
article number or quoting it (identifiers are resolved by code, ADR-022; the embedder must learn
meaning). About a quarter of the questions are in the other language (cross-lingual cases). The
model is the pinned local profile; nothing leaves the machine. Resumable: ids already written are
skipped.

    uv run python -m scripts.embed_adapt.gen_queries data/embed_adapt/units.jsonl \
        data/embed_adapt/queries.jsonl [--model gemma4:26b-a4b-it-qat]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
import urllib.request
from pathlib import Path

SEED = 20261129
SCHEMA = {
    "type": "object",
    "properties": {"question": {"type": "string"}},
    "required": ["question"],
}
ASK = {
    "es": ("Escribe UNA pregunta en español, como la haría un abogado o un cliente en México, que se "
           "responda con el fragmento de abajo. No menciones el número de artículo ni copies frases "
           "del fragmento; usa tus propias palabras. Máximo 25 palabras."),
    "en": ("Write ONE question in English, as a lawyer or a client would ask it, that the fragment "
           "below answers. Do not mention the article or section number and do not copy phrases "
           "from the fragment; use your own words. At most 25 words."),
}  # fmt: skip


def ask(url: str, model: str, prompt: str) -> str:
    body = {"model": model, "prompt": prompt, "stream": False, "format": SCHEMA, "think": False,
            "options": {"temperature": 0.7, "seed": SEED, "num_ctx": 4096, "num_predict": 120}}  # fmt: skip
    req = urllib.request.Request(f"{url}/api/generate", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})  # fmt: skip
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())["response"]
    return str(json.loads(out)["question"]).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("units", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--model", default="gemma4:26b-a4b-it-qat")
    ap.add_argument("--url", default="http://localhost:11434")
    a = ap.parse_args()
    done = set()
    if a.out.exists():
        done = {
            json.loads(line)["cite_id"] for line in a.out.read_text(encoding="utf-8").splitlines()
        }
    rng = random.Random(SEED)
    units = [json.loads(line) for line in a.units.read_text(encoding="utf-8").splitlines()]
    t0, n = time.time(), 0
    with a.out.open("a", encoding="utf-8") as f:
        for u in units:
            other = rng.random() < 0.25  # drawn for every unit, so the split is the same on resume
            if u["cite_id"] in done:
                continue
            lang = u["language"] if not other else ("en" if u["language"] == "es" else "es")
            try:
                q = ask(
                    a.url, a.model, f"{ASK[lang]}\n\n<fragmento>\n{u['text'][:3000]}\n</fragmento>"
                )
            except Exception as exc:  # one bad answer never stops the night
                sys.stderr.write(f"{u['cite_id']}: {exc}\n")
                continue
            if not q or len(q.split()) > 40:
                continue
            f.write(json.dumps({"cite_id": u["cite_id"], "stem": u["stem"], "law": u["law"],
                                "lang": lang, "query": q}, ensure_ascii=False) + "\n")  # fmt: skip
            f.flush()
            n += 1
            if n % 100 == 0:
                print(f"{n} questions, {(time.time() - t0) / n:.2f} s each", flush=True)
    print(f"done: {n} new questions", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
