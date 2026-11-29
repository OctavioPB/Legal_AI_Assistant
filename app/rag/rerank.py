"""Rerankers (WS3.T03). Baseline: dense re-scoring with the same local embedder.

`DenseReranker` embeds the query and each candidate and scores by cosine similarity. It is the
no-extra-download baseline; a cross-encoder replaces it ONLY if the golden suite shows it earns its
place (CLAUDE.md: measure each piece; Library-RAG's CPU reranker was 20x slower for no recall gain).
"""

from __future__ import annotations

from app.ingestion.embedders import cosine
from app.rag.search import QueryEmbedder


class DenseReranker:
    name = "bge-m3-dense-cosine"

    def __init__(self, embedder: QueryEmbedder) -> None:
        self._embedder = embedder

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        vectors = self._embedder.embed([query, *texts])
        q, rest = vectors[0], vectors[1:]
        return [cosine(q, v) for v in rest]


class CrossEncoderReranker:
    """Local cross-encoder (bge-reranker-v2-m3 by default): reads query and passage TOGETHER, so
    its score separates "answers the question" from "shares vocabulary" far better than a cosine.
    Runs on CPU in this setup (the installed torch has no CUDA); scores are sigmoid(logit) in 0..1.
    """

    def __init__(
        self,
        repo: str = "BAAI/bge-reranker-v2-m3",
        *,
        max_length: int = 512,
        batch_size: int = 8,
        threads: int | None = None,
    ) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        if threads:
            torch.set_num_threads(threads)
        self._torch = torch
        self._tok = AutoTokenizer.from_pretrained(repo)
        self._model = AutoModelForSequenceClassification.from_pretrained(repo).eval()
        self._max_length, self._batch = max_length, batch_size
        self.name = f"{repo.split('/')[-1]}"

    def score(self, query: str, texts: list[str]) -> list[float]:
        out: list[float] = []
        with self._torch.inference_mode():
            for i in range(0, len(texts), self._batch):
                batch = texts[i : i + self._batch]
                enc = self._tok(
                    [query] * len(batch), batch, padding=True, truncation="only_second",
                    max_length=self._max_length, return_tensors="pt",
                )  # fmt: skip
                logits = self._model(**enc).logits.view(-1)
                out.extend(float(x) for x in self._torch.sigmoid(logits))
        return out


QWEN3_RERANKER_REVISION = "e61197ed45024b0ed8a2d74b80b4d909f1255473"  # HF commit, read 2026-11-28
_QWEN_INSTRUCT = (
    "Given a legal question, judge whether the statute passage answers it "
    "or contains the rule it asks for"
)


class QwenReranker:
    """ADR-047: Qwen3-Reranker-0.6B (Apache-2.0), scored as the model card documents: a causal LM
    asked a fixed yes/no question; the score is P("yes") from the last token's logits. Pinned to one
    Hugging Face commit. Runs on CPU here (torch has no CUDA). The instruction is fixed text, never
    user text; the query and passage go in their own slots."""

    def __init__(
        self,
        repo: str = "Qwen/Qwen3-Reranker-0.6B",
        *,
        revision: str = QWEN3_RERANKER_REVISION,
        max_length: int = 1024,
        batch_size: int = 4,
        threads: int | None = None,
    ) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if threads:
            torch.set_num_threads(threads)
        self._torch = torch
        self._tok = AutoTokenizer.from_pretrained(repo, revision=revision, padding_side="left")
        self._model = AutoModelForCausalLM.from_pretrained(repo, revision=revision)
        self._model.eval()  # type: ignore[no-untyped-call]  # transformers' stub leaves it untyped
        self._yes = self._tok.convert_tokens_to_ids("yes")
        self._no = self._tok.convert_tokens_to_ids("no")
        self._prefix = (
            "<|im_start|>system\nJudge whether the Document meets the requirements based on the "
            'Query and the Instruct provided. Note that the answer can only be "yes" or "no".'
            "<|im_end|>\n<|im_start|>user\n"
        )
        self._suffix = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        self._max_length, self._batch = max_length, batch_size
        self.name = f"qwen3-reranker-0.6b@{revision[:8]}"

    def score(self, query: str, texts: list[str]) -> list[float]:
        out: list[float] = []
        with self._torch.inference_mode():
            for i in range(0, len(texts), self._batch):
                pairs = [
                    f"{self._prefix}<Instruct>: {_QWEN_INSTRUCT}\n<Query>: {query}\n"
                    f"<Document>: {t}{self._suffix}"
                    for t in texts[i : i + self._batch]
                ]
                enc = self._tok(pairs, padding=True, truncation=True,
                                max_length=self._max_length, return_tensors="pt")  # fmt: skip
                last = self._model(**enc).logits[:, -1, :]
                pair = self._torch.stack([last[:, self._no], last[:, self._yes]], dim=1)
                probs = self._torch.softmax(pair.float(), dim=1)[:, 1]
                out.extend(float(x) for x in probs)
        return out
