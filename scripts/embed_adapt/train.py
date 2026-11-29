# ruff: noqa: E501  (one-off measurement script; long SQL and prompt lines kept whole)
"""ADR-046 step 4: adapt bge-m3's dense embedding with LoRA on this corpus's hard negatives.

Runs in a SEPARATE environment with a CUDA build of torch (the project's own environment is
CPU-only and its lock file is not touched); see docs in ADR-046. The model is the pinned revision
BAAI/bge-m3@5617a9f6 (the same as ADR-037 A). Dense embedding = the [CLS] vector, L2-normalised, as
Ollama's bge-m3 GGUF serves it (pooling type 2). Loss: InfoNCE over the batch's positives, the
batch's hard negatives and every other query's passages (in-batch negatives), temperature 0.02.
The merged model is written in Hugging Face format next to the sentence-transformers pooling files,
so llama.cpp's converter produces the same kind of F16 GGUF as the original.

    .venv/Scripts/python.exe train.py --data data/embed_adapt --base base --out adapted
"""

from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import time
from pathlib import Path

import torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
from transformers import AutoModel, AutoTokenizer

SEED = 20261129


def load(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def encode(model, tok, texts: list[str], max_len: int, device: str) -> torch.Tensor:  # type: ignore[no-untyped-def]
    batch = tok(texts, padding=True, truncation=True, max_length=max_len, return_tensors="pt").to(
        device
    )
    out = model(**batch).last_hidden_state[:, 0]
    return F.normalize(out.float(), dim=-1)


@torch.no_grad()
def recall_at(model, tok, rows, k: int, max_len: int, device: str) -> float:  # type: ignore[no-untyped-def]
    """Dev sanity check: the positive ranked within k among its own hard negatives + all positives."""
    model.eval()
    passages = list(dict.fromkeys([r["positive"] for r in rows]))
    pvec = torch.cat(
        [
            encode(model, tok, passages[i : i + 16], max_len, device)
            for i in range(0, len(passages), 16)
        ]
    )
    hits = 0
    for i in range(0, len(rows), 16):
        chunk = rows[i : i + 16]
        q = encode(model, tok, [r["query"] for r in chunk], 64, device)
        for j, r in enumerate(chunk):
            negs = r["negatives"]
            nvec = encode(model, tok, negs, max_len, device) if negs else pvec[:0]
            scores = torch.cat([q[j] @ pvec.T, q[j] @ nvec.T])
            pos = passages.index(r["positive"])
            rank = int((scores > scores[pos]).sum())
            hits += rank < k
    model.train()
    return hits / len(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--negs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--temperature", type=float, default=0.02)
    ap.add_argument("--max-len", type=int, default=448)
    a = ap.parse_args()
    random.seed(SEED)
    torch.manual_seed(SEED)
    device = "cuda"
    tok = AutoTokenizer.from_pretrained(a.base)
    model = AutoModel.from_pretrained(a.base, dtype=torch.bfloat16).to(device)
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    lora = LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05,
                      target_modules=["query", "key", "value", "dense"])  # fmt: skip
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()
    train, dev = load(a.data / "train.jsonl"), load(a.data / "dev.jsonl")
    print(
        f"dev recall@5 before: {recall_at(model, tok, dev, 5, a.max_len, device):.3f}", flush=True
    )
    opt = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.01
    )
    steps = a.epochs * math.ceil(len(train) / a.batch)
    warm = max(1, steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * max(0.0, (steps - s) / max(1, steps - warm))
    )
    log = []
    step, t0 = 0, time.time()
    model.train()
    for epoch in range(a.epochs):
        order = train[:]
        random.shuffle(order)
        for i in range(0, len(order), a.batch):
            b = order[i : i + a.batch]
            passages = [r["positive"] for r in b]
            for r in b:
                passages += list(r["negatives"])[: a.negs]
            with torch.autocast("cuda", dtype=torch.bfloat16):
                q = encode(model, tok, [r["query"] for r in b], 64, device)
                p = encode(model, tok, passages, a.max_len, device)
            logits = q @ p.T / a.temperature  # positive of query j is passage j
            loss = F.cross_entropy(logits, torch.arange(len(b), device=device))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 25 == 0:
                print(f"epoch {epoch} step {step}/{steps} loss {loss.item():.4f} "
                      f"{(time.time() - t0) / step:.2f} s/step", flush=True)  # fmt: skip
                log.append({"step": step, "loss": round(loss.item(), 4)})
        r5 = recall_at(model, tok, dev, 5, a.max_len, device)
        print(f"epoch {epoch} dev recall@5: {r5:.3f}", flush=True)
        log.append({"epoch": epoch, "dev_recall_at_5": round(r5, 4)})
    merged = model.merge_and_unload()
    a.out.mkdir(parents=True, exist_ok=True)
    merged.to(torch.float32).save_pretrained(a.out, safe_serialization=True)
    tok.save_pretrained(a.out)
    for extra in ("modules.json", "1_Pooling"):
        src = a.base / extra
        dst = a.out / extra
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy(src, dst)
    (a.out / "train_log.json").write_text(json.dumps({"args": {k: str(v) for k, v in vars(a).items()},
                                                       "n_train": len(train), "n_dev": len(dev),
                                                       "log": log}, indent=1), encoding="utf-8")  # fmt: skip
    peak = torch.cuda.max_memory_allocated() / 2**30
    print(
        f"saved {a.out} in {(time.time() - t0) / 60:.1f} min, peak GPU memory {peak:.2f} GiB",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
