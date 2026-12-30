# Measured results and known limits

> Technical reference for [Legal AI Assistant](../../README.md).

## Measured results

Seventeen golden suites, local models (the three columns below; the state suites are reported in their ADRs); the run records are in `evals/runs/`. In brackets, the exact 95 %
(Clopper-Pearson) interval: `uv run python -m evals.run --intervals <run>` (ADR-032).

| Metric | Main suite, Gemma 4 26B (default), 2026-12-09 | Branches suite (amparo, administrative, immigration, tax, electoral), 2026-11-30 | Main suite, Qwen 3 4B, 2026-11-09 |
|---|---|---|---|
| Recall (gold in the context) | 22 of 22 [85–100 %] | 16 of 19 [60–97 %] | 20 of 20 [83–100 %] |
| Jurisdiction leakage | 0 of 25 [0–14 %] | 0 of 21 [0–16 %] | 0 of 25 [0–14 %] |
| Citation precision | 57 of 57 [94–100 %] | 67 of 67 [95–100 %] | 4 of 4 [40–100 %] |
| Correct refusals | 3 of 3 [29–100 %] | 2 of 2 [16–100 %] | 5 of 5 [48–100 %] |
| False refusals | 1 of 22 [0–23 %] | 1 of 19 [0–26 %] | 17 of 20 [62–97 %] |
| Median time per answered case | 66 s | 20 s | 19 s |

The main-suite column is `golden-20261209T044547Z-adr109-golden_v2-full`, the configuration in production: index
generation 8 (ADR-006, 102), `conversar@v2` (ADR-109), typed records with `dossier_builder_typed@v2` (ADR-033), five
fragments of context (ADR-042) and the state's own law first (ADR-054 B). It has 22 answer cases since gd2-018 (income
tax, ADR-092) and gd2-019 (California privacy, ADR-095) became answerable as their laws were loaded. Its median time is
twice the 31 s of 2026-11-30 and its median retrieval was 7.8 s, against the 0.6 s measured in ADR-041: that run looks
slowed by the models being swapped in and out of memory, and it has not been re-measured. The branches column is
`golden-20261201T005918Z-adr092-branches-full`. The states suite answered 21 of 21 with 0
leakage before the corpus grew on 2026-12-01 and 19 of 21 after it (ADR-095), the federal-codes suite 8 of 9 with 26 of 26 valid citations, and the temporal track 4 of 4. The Qwen column was
measured on an earlier index and free text, and has not been re-run.

Read these with their limits:

- **The cases were drafted with AI and no lawyer has reviewed them.** Until that review, no
  release gate counts. A set written from the corpus inherits its vocabulary and overstates
  performance.
- **One case moves a rate by 4 to 5 points, and the intervals are wide.** "0 leaks in 25 cases" only bounds the
  leakage rate below 14 %; bounding it below 1 % from tests alone takes about 300 cases with none. `--compare`
  calls a change an improvement only when an exact McNemar test on the flipped cases gives p < 0.05.
- **Citation precision is 1.00 by construction** (the validator rejects everything else). It
  proves provenance, not that a paraphrase is faithful. That check is still human.
- The remote Claude profile has not been measured.
- **Lawyers can now grade answers inside the product** (ADR-094), which is how these rates are meant to move from
  "drafted by AI" to "graded by lawyers"; no grade exists yet.

**End-to-end case for lawyer review** ([docs/evaluation/EVALUACION-E2E.md](EVALUACION-E2E.md)). A fictional
labor case under Mexican law (a pregnant worker dismissed verbally, without written notice) run through
every tool with the local model, then packaged for a practising lawyer to grade each answer against the
full text of every cited article. First run, 2026-11-17: 8 of 9 answers delivered; the brief verifier
caught every seeded error and one the team made by accident; the key-points sheet was refused (the
model cited units it was not shown). Reading the answers showed several citations to real articles that
do not apply to the case (for example a two-year limitation period where the law gives two months).
The validator cannot catch these: it proves provenance, not legal fit. The lawyer's review is pending.

Two changes worth reading as examples of the method:

- **ADR-022.** Explicit references are resolved by a citation grammar instead of ranked.
  Recall@8 went from 0.90 to 1.00 with no case worse. Two plausible alternatives were measured
  and rejected.
- **ADR-023.** Found by reading a review sheet, not by a metric: an answer cited the right id
  and paraphrased the neighbouring section. The context unit became the apartado.
- **ADR-052.** A parsing fix made one question ("¿qué establece actualmente el artículo 15-C?") go from
  answered to refused. Sending the model its real prompt with one thing changed at a time showed why: the
  correct fragment opened with a long multi-law decree title. Decree headings became hidden units, the decree's
  date moved into the citation, and the question was answered 4 of 4 times with no other case worse.

## Known limits

- Scanned PDF pages are read by OCR (Tesseract, on the machine). A page read with low confidence is left out and
  reported, never cited; OCR text can still contain a misread word, and the source viewer says the text came from OCR.
  The brief verifier does not read scans yet.
- Case law is not loaded; the corpus is statutes (regulations only for four municipalities). 164 of the 345 laws are
  updated only when a person brings the new file (see "Keeping it current"); Oaxaca has no law of its own loaded.
- An answer takes half a minute to a minute with the local 26B model on an 8 GB GPU: 20-31 s median over the
  answered cases of the golden runs of 2026-11-30, 66 s in the main run of 2026-12-09 (see Measured results),
  28 s on four short cases with `OLLAMA_MAX_LOADED_MODELS=3` (ADR-041; 61 s without it), longer when it regenerates.
- The refusal threshold was calibrated on statute text with AI-drafted probe sets; a question about a
  firm's own contract fell just under it in the end-to-end case. The same threshold gives the same rates on
  the current index (ADR-007), and requiring a second fragment above it separates worse.
- A citation can be real and verified yet point to an article that does not govern the case. Only a
  lawyer's review catches that today ([docs/evaluation/EVALUACION-E2E.md](EVALUACION-E2E.md)). Code catches two
  narrow cases: an LFT article from a special or collective regime cited for an ordinary relationship
  (ADR-031, a warning), and a decree credited with a change its own list does not make (ADR-051).
- Rebuilding the index after a chunker change takes about an hour on this machine for ~376 000 chunks, reusing
  the vectors of unchanged text (ADR-006, 102); on Windows the embedder can run out of local sockets, and the
  rebuild waits and retries.
- A conversation can read the law as of the date of the facts (ADR-050), but only 109 of the 345 laws have a known
  start of validity (read from each file's reform header), and older versions are rarely loaded, so most dated
  questions are refused with that reason rather than answered from today's text.
- The key-points sheet is refused some of the time: it only delivers when every point verifies against
  the matter's sources.
- Designed but not built: Celery workers, a deployed LiteLLM proxy, tracing, an NLI judge, billing and per-plan features.
- LAN mode is plain HTTP: acceptable on a private office network, not on a shared one.

This is a research tool for lawyers. It does not replace professional judgment.
