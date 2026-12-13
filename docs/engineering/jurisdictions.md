# Jurisdiction Rules

- Source of truth: `jurisdictions` table (closed catalog). UI selectors and SessionContext
  validate against it. Free-text state/city anywhere in a query path is a bug.
- Stacking semantics: municipal selection ⇒ include its state + federal. State ⇒ + federal.
  NEVER include sibling states/municipalities. Federal-only sessions see federal only.
- All predicate logic lives in `app/rag/jurisdiction.py::build_jurisdiction_predicate()`.
  Property tests in `tests/rag/test_jurisdiction_predicate.py` enumerate: (a) no sibling leakage,
  (b) stacking correctness, (c) US/MX symmetry, (d) is_current default.
- Cross-jurisdiction questions: do not silently widen scope. The assistant tells the user to
  change the jurisdiction selector. Widening is a user action, never an inference.
- Query rewriting, translation and follow-up planning (ADR-009) operate on text only. They never
  produce, change or infer `state_code`/`municipality`/`level`; the predicate is built from the
  validated SessionContext alone. Test: a rewrite that names another state leaves the predicate
  untouched.
- Eval distractors for isolation pair same-numbered articles across states (and the repealed
  version of the same article); a case without them measures nothing.
- Temporal queries ("qué decía antes de la reforma") set `include_historical=true` explicitly;
  responses must carry vigencia warnings.
- As of a date (ADR-050): `SessionContext.as_of` (from `conversations.as_of_date`, chosen at creation in a date field,
  never inferred from text) replaces "current only" with "the version whose KNOWN validity covers that date"
  (`documents.valid_from <= D < valid_to`), inside `build_jurisdiction_predicate()` like every other scope rule. A
  version with unknown dates never covers a date; firm documents are always searched; `as_of` and
  `include_historical` exclude each other. A dated session with no covering version is refused with
  `retrieval.no_version_as_of` before any model call. Today only the CPF of 2026-11-13 has a known start date, so most
  dated questions are refused: honest, and the reason to load dated versions (ADR-050 C).
- Navigator and verifier (features 1/2): browsing a law is an explicit user choice of THAT law, never a widening
  of a conversation's scope; the verifier resolves explicit references in a brief against the whole loaded
  corpus (it answers "does this exist / is it current / is this quotation verbatim", it generates nothing).
  A law it cannot name from the closed catalog is reported as not loaded / not identified, never guessed.
- A catalog row may have no sources (Nevada, migration 0018: its official site refuses automated downloads,
  ADR-053). A session there is refused for lack of sources; nothing from another state is offered instead.
  Mexico City's official sources refuse automation (the Consejería's robots.txt disallows the folder of its codes,
  the Congress' host fails its TLS check; ADR-095, ADR-100). Since ADR-101 a person brought its Constitution and five
  codes through the inbox: a CDMX session stacks them and federal law. Since ADR-114 the watcher reads the
  Consejería's LISTING pages (robots.txt does not disallow them) and reports a different file; it never requests the PDFs.
- Mérida (migration 0026, ADR-095) is the first municipality outside Nuevo León with sources: a Mérida session
  stacks Mérida, Yucatán and the federation.
- Tijuana and León (migration 0027, ADR-096) stack the same way (Tijuana + Baja California + federation; León +
  Guanajuato + federation). Illinois, Washington and New Mexico are US state rows (0027). Guadalajara is a catalog
  row with no municipal sources: a Guadalajara session sees Jalisco's and federal law only.
- San Luis Potosí has sources since ADR-112 and Oaxaca since ADR-121 (a person brought their Constitutions and codes through the inbox). Before that, Oaxaca (ADR-110) and San Luis Potosí (ADR-097) had catalog rows and no sources: their Congress sites do not
  answer (refused connections), and Oaxaca's only reachable copy (the Cámara de Diputados library) is a 1998
  compilation, not law in force. A session there saw federal law only, so a question the federal codes also answer
  (homicide, CPF) was answered from federal law, with ADR-054's notice. Veracruz has sources since ADR-110 (its site
  answers again), as do Chihuahua and the remaining branches of BC, GTO, JAL, MICH and NL.
- Matter scope (ADR-025) lives in the same predicate: a chunk that belongs to a matter is searched only by a
  session of that matter (`SessionContext.matter_id`, taken from the conversation, never from text). A firm
  document is filed under a catalog jurisdiction and stacks like any other source.
- Reforms (ADR-017): a new version is a new document with new versioned `cite_id`s; the old one keeps
  `is_current=false`. Lineage maps old to new per unit; only `unchanged` units are carried forward silently.
