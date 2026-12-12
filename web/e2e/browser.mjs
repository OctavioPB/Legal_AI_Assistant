// Real-browser checks (system Edge via playwright-core; no browser download).
//   npm run build && npx next start -p 3100   (in another terminal)  then:  node e2e/browser.mjs
// Verifies what unit tests cannot: language switching WITHOUT a reload, theme, keyboard,
// focus visibility, CSP violations, external requests and axe accessibility rules.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:3100";
const require = createRequire(import.meta.url);
const axeSource = readFileSync(require.resolve("axe-core/axe.min.js"), "utf-8");
const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  — " + detail : ""}`);
};

// A syntactically valid, unexpired JWT-shaped cookie so the proxy lets us into "/".
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
const session = `${b64({ alg: "HS256" })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`;

const browser = await chromium.launch({ channel: "msedge", headless: true });
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
await context.addCookies([{ name: "session", value: session, url: BASE }]);
// No API on purpose: the shell, i18n, theme and a11y are checked against a stubbed gateway (the
// workspace loads the closed catalogs on mount; without them it shows the catalog error instead).
const J = (id, country, level, state_code, municipality, name_es, name_en = name_es) => ({ id, country, level, state_code, municipality, name_es, name_en });
const RUN_ID = "7c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f";
// ADR-061: a comparison that was cancelled after its first jurisdiction (one answered, one pending)
const RUN = { id: RUN_ID, kind: "compare", status: "cancelled", query: "¿Cuándo existe un contrato de arrendamiento?",
  jurisdiction_ids: [2, 5], created_at: "2026-11-28T20:00:00Z", finished_at: "2026-11-28T20:01:10Z", error_key: null, progress: {},
  cells: [
    { jurisdiction_id: 2, label: "Federal (México) + Nuevo Leon", status: "answered", reason: null, only_federal_scope: false,
      result: { request_id: "r1", status: "answered", refusal_block: null, refusal_reason: null,
        answer: "Hay arrendamiento cuando las dos partes se obligan recíprocamente [cite: MX-NL-CCNL-ART2295-v2026.11].",
        citations: [{ cite_id: "MX-NL-CCNL-ART2295-v2026.11", citation_string: "Código Civil para el Estado de Nuevo León, art. 2295" }] } },
    { jurisdiction_id: 5, label: "Federal (EE. UU.) + California", status: "pending" },
  ] };
const CASE_ID = "3c4d5e6f-7a8b-4c9d-8e0f-1a2b3c4d5e6f";
// ADR-058: a case whose automatic debate stopped at round 2's attack (no support in the sources)
const CASE_CONV = { id: CASE_ID, kind: "case", title: "Despido sin aviso", language: "es", jurisdiction_id: 1, persona: "labor",
  include_historical: false, case: { side: "actor", facts: "La trabajadora fue despedida sin aviso escrito.", claim: "Reinstalación" },
  created_at: "2026-11-28T20:00:00Z", updated_at: "2026-11-28T20:03:00Z", message_count: 4, matter_id: null, mine: true, model_profile: "gemma", as_of: null };
const msg = (seq, role, action, content, status, round, citations = [], request_id = null) => ({ seq, role, action, content, status, refusal_reason: status === "refused" ? "retrieval.below_threshold" : null,
  citations, request_id, created_at: "2026-11-28T20:01:00Z", debate_round: round });
// ADR-081: the verification receipt of round 1's attack; the cited unit was amended after the answer
const RECEIPT_RID = "7e6d5c4b-3a29-4180-9f7e-6d5c4b3a2918";
const RECEIPT = { request_id: RECEIPT_RID, status: "answered", answered_at: "2026-11-28T20:01:00Z", checked_at: "2026-11-30T10:00:00Z", model_id: "gemma4:26b-a4b-it-qat",
  attempts: 1, regenerations: 0, retrieved: 5, grounded: true, refusal_reason: null, citations: 1, citations_resolved: 1, sentences: 1,
  quotes: [], quotes_verified: 0, not_verified: ["faithfulness", "applicability", "completeness"],
  units: [{ cite_id: "MX-FED-LFT-ART47-FRACXV-v2026.10.01", citation_string: "Ley Federal del Trabajo, art. 47, fracc. XV", version_label: "2026.10.01", valid_from: "2026-10-01", valid_to: null,
    current: false, change: "amended", successor: "MX-FED-LFT-ART47-FRACXV-v2026.12.01", successor_citation: "Ley Federal del Trabajo, art. 47, fracc. XV (2026.12.01)", changed_on: "2026-12-01" }] };
// ADR-081: a research file whose "Exportar PDF" prints each answer's receipt
const RESEARCH_ID = "5b4a3928-1706-4f5e-9d8c-7b6a59483726";
const RESEARCH_RID = "2a3b4c5d-6e7f-4801-9a2b-3c4d5e6f7081";
const RESEARCH_DETAIL = { conversation: { ...{ id: RESEARCH_ID, kind: "research", title: "Rescisión", language: "es", jurisdiction_id: 1, persona: "labor",
  include_historical: false, case: null, created_at: "2026-11-28T20:00:00Z", updated_at: "2026-11-28T20:03:00Z", message_count: 2, matter_id: null, mine: true, model_profile: "gemma", as_of: null } },
  messages: [
    { seq: 1, role: "user", action: "research", content: "¿Cuándo puede rescindir el patrón?", status: null, refusal_reason: null, citations: [], request_id: null, created_at: "2026-11-28T20:01:00Z", debate_round: null },
    { seq: 2, role: "assistant", action: "research", content: "La falta de probidad es causa de rescisión [cite: MX-FED-LFT-ART47-FRACII-v2026.10.01].", status: "answered", refusal_reason: null,
      citations: [{ cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", citation_string: "Ley Federal del Trabajo, art. 47, fracc. II" }], request_id: RESEARCH_RID, created_at: "2026-11-28T20:02:00Z", debate_round: null },
  ] };
const CASE_CITE = [{ cite_id: "MX-FED-LFT-ART47-FRACXV-v2026.10.01", citation_string: "Ley Federal del Trabajo, art. 47, fracc. XV" }];
const CASE_DETAIL = { conversation: CASE_CONV, messages: [
  msg(1, "user", "attack", "El despido fue injustificado: no hubo aviso por escrito.", null, null),
  msg(2, "assistant", "attack", "La falta de aviso escrito no basta por sí sola [cite: MX-FED-LFT-ART47-FRACXV-v2026.10.01].", "answered", 1, CASE_CITE, RECEIPT_RID),
  msg(3, "assistant", "strengthen", "La falta de aviso escrito presume injustificado el despido [cite: MX-FED-LFT-ART47-FRACXV-v2026.10.01].", "answered", 1, CASE_CITE),
  msg(4, "assistant", "attack", "<insuficiente>retrieval.below_threshold</insuficiente>", "refused", 2),
] };
const CASE_DEBATE = { id: "9d8c7b6a-5f4e-4d3c-8b2a-1f0e9d8c7b6a", kind: "debate", status: "done", query: "El despido fue injustificado: no hubo aviso por escrito.",
  rounds: 2, stop_reason: "refused_step", progress: {}, error_key: null, created_at: "2026-11-28T20:00:00Z", finished_at: "2026-11-28T20:03:00Z",
  cells: [{ round: 1, action: "attack", status: "answered", seq: 2 }, { round: 1, action: "strengthen", status: "answered", seq: 3 },
    { round: 2, action: "attack", status: "refused", seq: 4, reason: "retrieval.below_threshold" }, { round: 2, action: "strengthen", status: "not_run", reason: "refused_step" }] };
const STUBS = {
  me: { email: "e2e@demo.local", display_name: "E2E", role: "member", preferred_language: "es-MX" },
  "catalog/jurisdictions": [
    J(1, "MX", "federal", null, null, "Federal (México)", "Federal (Mexico)"),
    J(2, "MX", "state", "NL", null, "Nuevo León"),
    J(3, "MX", "municipal", "NL", "Monterrey", "Monterrey, Nuevo León"),
    J(4, "US", "federal", null, null, "Federal (EE. UU.)", "Federal (USA)"),
    J(5, "US", "state", "CA", null, "California"),
  ],
  "catalog/personas": [{ code: "general", label_es: "General", label_en: "General" }, { code: "labor", label_es: "Laboral", label_en: "Labor" }],
  conversations: [], // ADR-016: an empty history in every workspace
  "compare/runs": [RUN],
  [`conversations/${CASE_ID}`]: CASE_DETAIL,
  [`conversations/${CASE_ID}/debate`]: CASE_DEBATE,
  [`conversations/${CASE_ID}/receipts/${RECEIPT_RID}`]: RECEIPT,
  [`conversations/${RESEARCH_ID}`]: RESEARCH_DETAIL,
  [`conversations/${RESEARCH_ID}/receipts/${RESEARCH_RID}`]: { ...RECEIPT, request_id: RESEARCH_RID, units: [{ ...RECEIPT.units[0], cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", citation_string: "Ley Federal del Trabajo, art. 47, fracc. II", current: true, change: null, successor: null, successor_citation: null, changed_on: null }] },
  [`compare/runs/${RUN_ID}`]: RUN,
  // features 1, 2, 5, 6 (Brand.md 9): enough for every tool page to render its real states
  laws: [{ official_id: "LFT", title: "Ley Federal del Trabajo", doc_type: "ley", language: "es", version_label: "2026.10.01", valid_from: "2026-10-01", jurisdiction_id: 1, jurisdiction_es: "Federal (México)", jurisdiction_en: "Federal (Mexico)", last_reform: "2026-10-01" },
    // ADR-057: two more laws so Comparar renders both country groups
    { official_id: "CC_NL", title: "Codigo Civil para el Estado de Nuevo Leon", doc_type: "codigo", language: "es", version_label: "2026.11", valid_from: null, jurisdiction_id: 2, jurisdiction_es: "Nuevo Leon", jurisdiction_en: "Nuevo Leon", last_reform: null },
    { official_id: "CA_LABOR_CODE", title: "California Labor Code", doc_type: "statute", language: "en", version_label: "2025", valid_from: null, jurisdiction_id: 5, jurisdiction_es: "California", jurisdiction_en: "California", last_reform: null }],
  "laws/LFT/toc": [{ path: "d.tsegundo", node_type: "titulo", label: "TITULO SEGUNDO", heading: "Relaciones Individuales de Trabajo", children: [
    { path: "d.tsegundo.civ", node_type: "capitulo", label: "CAPITULO IV", heading: "Rescisión de las relaciones de trabajo", children: [
      { path: "d.tsegundo.civ.art47", node_type: "articulo", label: "Artículo 47", heading: "Son causas de rescisión…", children: [] },
      { path: "d.tsegundo.civ.art48", node_type: "articulo", label: "Artículo 48", heading: "El trabajador podrá solicitar…", children: [] }] }] }],
  "laws/LFT/find": { path: "d.tsegundo.civ.art48", label: "Artículo 48" },
  "laws/LFT/node": { official_id: "LFT", law_title: "Ley Federal del Trabajo", version_label: "2026.10.01", path: "d.tsegundo.civ.art47", node_type: "articulo", label: "Artículo 47",
    text: "Artículo 47.- Son causas de rescisión de la relación de trabajo, sin responsabilidad para el patrón:\n\nII. Incurrir el trabajador en faltas de probidad, honradez o acoso durante sus labores;",
    trail: [{ path: "d.tsegundo", label: "TITULO SEGUNDO" }, { path: "d.tsegundo.civ", label: "CAPITULO IV" }], children: [],
    citables: [{ cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", citation_string: "Ley Federal del Trabajo, art. 47, fracc. II", label: "Fracción II", text: "II. Incurrir…", is_current: true }],
    prev_path: null, next_path: "d.tsegundo.civ.art48",
    reforms: [{ cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", previous_cite_id: "MX-FED-LFT-ART47-FRACII-v2026.05.14", change: "amended", published_on: "2026-10-01", previous_version: "2026.05.14" }] },
  "laws/LFT/history": [
    { document_id: "d1", version_label: "2026.05.14", valid_from: null, valid_to: "2026-10-01", current: false, text: "II. Incurrir el trabajador en faltas de probidad u honradez durante sus labores;" },
    { document_id: "d2", version_label: "2026.10.01", valid_from: "2026-10-01", valid_to: null, current: true, text: "II. Incurrir el trabajador en faltas de probidad, honradez o acoso durante sus labores;" }],
  matters: [{ id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", title: "Pérez vs. ACME", client_ref: "EXP-12", description: "", status: "open", role: "owner", members: 2, items: 1, created_at: "2026-11-08T10:00:00Z", updated_at: "2026-11-08T10:00:00Z" }],
  "matters/colleagues": [{ user_id: "u2", display_name: "Mario", email: "mario@demo.local" }],
  "matters/0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b": { matter: { id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", title: "Pérez vs. ACME", client_ref: "EXP-12", description: "Despido sin aviso escrito.", status: "open", role: "owner", members: 2, items: 1, created_at: "2026-11-08T10:00:00Z", updated_at: "2026-11-08T10:00:00Z" },
    members: [{ user_id: "u1", display_name: "E2E", email: "e2e@demo.local", role: "owner" }, { user_id: "u3", display_name: "Lucía", email: "lucia@demo.local", role: "member" }],
    notes: [{ id: "n1", body: "Audiencia el 3 de diciembre.", author: "E2E", mine: true, created_at: "2026-11-08T10:00:00Z" }],
    sources: [{ id: "s1", cite_id: "MX-FED-LFT-ART47-FRACII-v2026.05.14", citation_string: "Ley Federal del Trabajo, art. 47, fracc. II", note: "", added_by: "E2E", added_at: "2026-11-08T10:00:00Z", change: "amended", current_cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01" }],
    reports: [],
    // ADR-085: a paragraph of the dismissal letter linked to the article it invokes, amended since
    links: [{ id: "l1", document_cite_id: "CF-DCARTA0001-S2", document_citation: "«Carta de despido», párr. 2", document_title: "Carta de despido",
      law_cite_id: "MX-FED-LFT-ART47-FRACII-v2026.05.14", law_citation: "Ley Federal del Trabajo, art. 47, fracc. II", note: "La carta invoca falta de probidad.",
      created_by: "E2E", created_at: "2026-11-30T10:00:00Z", change: "amended", current_cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", changed_on: "2026-10-01" }] },
  // ADR-088: LAN devices, ADR-089: the firm's users, ADR-090: one search over every matter
  "lan/devices": { enabled: true, url: "http://192.168.1.10:3180", devices: [{ id: "a1b2c3d4e5f6", name: "iPhone", created: "2026-11-30T10:00:00Z", last_seen: "2026-11-30T11:00:00Z", expires: "2026-12-30T10:00:00Z" }] },
  "firm/users": { plan: "despacho", seats: 10, active: 2, available: 8, users: [
    { id: "u1", email: "e2e@demo.local", display_name: "E2E", role: "admin", status: "active", preferred_language: "es-MX" },
    { id: "u2", email: "mario@demo.local", display_name: "Mario", role: "member", status: "active", preferred_language: "es-MX" }] },
  "matters-search/search": { query: "probidad", truncated: false, hits: [
    { kind: "document", title: "Carta de despido", snippet: "faltas de probidad", cite_id: "CF-DCARTA0001-S2", conversation_id: null, matter_id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", matter_title: "Pérez vs. ACME", conversation_kind: null, rank: 0.4 }] },
  // ADR-086: the matter's search (the stub ignores the query)
  "matters/0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b/search": { query: "probidad", truncated: false, hits: [
    { kind: "document", title: "Carta de despido", snippet: "se rescinde la relación por faltas de probidad durante sus labores", cite_id: "CF-DCARTA0001-S2", conversation_id: null, rank: 0.4 },
    { kind: "link", title: "", snippet: "La carta invoca falta de probidad.", cite_id: "MX-FED-LFT-ART47-FRACII-v2026.05.14", conversation_id: null, rank: 0.2 }] },
  "verify/reports": [],
  // ADR-025 (Brand.md 9.7): one file of a matter ready, one being processed, one that failed
  files: [
    { id: "f0000000-0000-4000-8000-000000000001", title: "Contrato de servicios", kind: "contrato", language: "es", jurisdiction_id: 1, matter_id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", status: "ready", error_key: null, pages: null, chunk_count: 7, source_format: "docx", created_at: "2026-11-14T10:00:00Z", mine: true, uploaded_by_name: "E2E", can_delete: true, ocr_pages: [], ocr_excluded_pages: [], ocr_confidence: null, amount_mismatch_units: [] },
    { id: "f0000000-0000-4000-8000-000000000002", title: "Demanda inicial", kind: "escrito", language: "es", jurisdiction_id: 1, matter_id: null, status: "failed", error_key: "no_text", pages: null, chunk_count: null, source_format: "pdf", created_at: "2026-11-14T09:00:00Z", mine: false, uploaded_by_name: "Mario", can_delete: false, ocr_pages: [], ocr_excluded_pages: [], ocr_confidence: null, amount_mismatch_units: [] },
  ],
  "files/f0000000-0000-4000-8000-000000000001/text": [
    { cite_id: "CF-D1A2B3C4D5E-S4", citation_string: "«Contrato de servicios», PRIMERA.- OBJETO", text: "PRIMERA.- OBJETO. La Prestadora se obliga a prestar servicios de asesoría jurídica. [texto de ejemplo]" },
    { cite_id: "CF-D1A2B3C4D5E-S7", citation_string: "«Contrato de servicios», CUARTA.- PENA CONVENCIONAL", text: "CUARTA.- PENA CONVENCIONAL. Tres meses de honorarios. [texto de ejemplo]" },
  ],
  reforms: { changes: [{ id: "c1", official_id: "LFT", title: "Ley Federal del Trabajo", old_version: "2026.05.14", new_version: "2026.10.01", published_on: "2026-10-01", detected_at: "2026-11-08T09:00:00Z", counts: { amended: 2, added: 2, derogated: 1, removed: 1, unchanged: 30 } }],
    checks: [{ official_id: "LFT", checked_at: "2026-11-08T09:00:00Z", outcome: "ingested", http_status: 200, detail: null }, { official_id: "CC_NL", checked_at: "2026-11-08T09:00:00Z", outcome: "skipped", http_status: null, detail: "inbox" }] },
  // ADR-027: the shared legal news feed (sample data)
  news: { refreshed_at: "2026-11-17T09:00:00Z", items: [
    { id: "n1", country: "MX", kind: "court", title: "La Suprema Corte resuelve un amparo en revisión [ejemplo]", url: "https://www.internet2.scjn.gob.mx/red2/comunicados/comunicado.asp?id=1", outlet: "Suprema Corte de Justicia de la Nación · Comunicado 1", official: true, published_at: null, first_seen_at: "2026-11-17T09:00:00Z", excerpt: null, terms: ["Suprema Corte", "amparo"], facts: {}, score: 6.5 },
    { id: "n2", country: "MX", kind: "reform", title: "Ley Federal del Trabajo", url: "/reformas?c=c1", outlet: "Vigilante de reformas", official: true, published_at: "2026-10-01T12:00:00Z", first_seen_at: "2026-11-08T09:00:00Z", excerpt: null, terms: ["ley"], facts: { counts: { amended: 2, added: 2 } }, score: 5.1 },
    { id: "n3", country: "MX", kind: "press", title: "Decidirá la Corte si atrae un litigio [ejemplo]", url: "https://www.jornada.com.mx/ejemplo", outlet: "La Jornada", official: false, published_at: "2026-11-16T08:00:00Z", first_seen_at: "2026-11-17T09:00:00Z", excerpt: "Extracto publicado por la fuente. [texto de ejemplo]", terms: ["Suprema Corte", "juicio"], facts: {}, score: 4.2 },
    // ADR-082: the United States feed
    { id: "n4", country: "US", kind: "rule", title: "Employee or Independent Contractor Status Under the FLSA [example]", url: "https://www.federalregister.gov/documents/example", outlet: "Federal Register", official: true, published_at: "2026-11-23T05:00:00Z", first_seen_at: "2026-11-24T09:00:00Z", excerpt: "This final rule rescinds the analysis for determining employee status. [example]", terms: ["rule", "employment law"], facts: {}, score: 6.0 },
    { id: "n5", country: "US", kind: "press", title: "Justices hear argument on overtime exemption [example]", url: "https://www.scotusblog.com/example", outlet: "SCOTUSblog", official: false, published_at: "2026-11-16T15:00:00Z", first_seen_at: "2026-11-17T09:00:00Z", excerpt: null, terms: ["Supreme Court"], facts: {}, score: 4.0 },
  ], sources: [
    { source_id: "fedreg_labor", outlet: "Federal Register", official: true, country: "US", checked_at: "2026-11-24T09:00:00Z", outcome: "collected" },
    { source_id: "scjn", outlet: "Suprema Corte de Justicia de la Nación", official: true, country: "MX", checked_at: "2026-11-17T09:00:00Z", outcome: "collected" },
    { source_id: "jornada_politica", outlet: "La Jornada", official: false, country: "MX", checked_at: "2026-11-17T09:00:00Z", outcome: "blocked" },
  ] },
  // ADR-028: the key-points sheet of the sample matter
  "matters/0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b/cheatsheets": [{"id":"5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b","matter_id":"0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b","created_at":"2026-11-17T10:00:00Z","created_by_name":"Ana","language":"es","model_profile":"gemma","status":"answered","content":"## PUNTOS CLAVE\n- La falta de probidad u honradez del trabajador es causa de rescisión sin responsabilidad para el patrón [cite: MX-FED-LFT-ART47-FRACII-v2026.10.01].\n- El trabajador puede pedir la reinstalación o la indemnización de tres meses de salario [cite: MX-FED-LFT-ART48-v2026.10.01].\n- La causa debe acreditarse con hechos concretos ocurridos durante las labores [cite: MX-FED-LFT-ART47-FRACII-v2026.10.01].\n## RIESGOS\n- La contraparte sostendrá que el despido fue injustificado y pedirá la reinstalación [cite: MX-FED-LFT-ART48-v2026.10.01].\n- [razonamiento estratégico] No hay constancia escrita del aviso de rescisión entregado al trabajador.\n## PREGUNTAS PARA EL CLIENTE\n- [razonamiento estratégico] ¿En qué fecha exacta ocurrió la falta y quién la presenció?\n- [razonamiento estratégico] ¿Se entregó al trabajador el aviso por escrito con la causa del despido?\n- [razonamiento estratégico] ¿Existen registros de asistencia, correos o videos de ese día?\n## TEMAS A REVISAR\n- [razonamiento estratégico] Confirmar el plazo de prescripción para la acción del trabajador.\n- [razonamiento estratégico] Reunir recibos de nómina y el contrato individual de trabajo.","citations":[{"cite_id":"MX-FED-LFT-ART47-FRACII-v2026.10.01","citation_string":"Ley Federal del Trabajo, art. 47, fracc. II"},{"cite_id":"MX-FED-LFT-ART48-v2026.10.01","citation_string":"Ley Federal del Trabajo, art. 48"}],"material":{"conversations":2,"notes":1,"saved_sources":1,"sources":2,"material_chars":3000}}],
  "matters/0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b/cheatsheets/5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b": {"id":"5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b","matter_id":"0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b","created_at":"2026-11-17T10:00:00Z","created_by_name":"Ana","language":"es","model_profile":"gemma","status":"answered","content":"## PUNTOS CLAVE\n- La falta de probidad u honradez del trabajador es causa de rescisión sin responsabilidad para el patrón [cite: MX-FED-LFT-ART47-FRACII-v2026.10.01].\n- El trabajador puede pedir la reinstalación o la indemnización de tres meses de salario [cite: MX-FED-LFT-ART48-v2026.10.01].\n- La causa debe acreditarse con hechos concretos ocurridos durante las labores [cite: MX-FED-LFT-ART47-FRACII-v2026.10.01].\n## RIESGOS\n- La contraparte sostendrá que el despido fue injustificado y pedirá la reinstalación [cite: MX-FED-LFT-ART48-v2026.10.01].\n- [razonamiento estratégico] No hay constancia escrita del aviso de rescisión entregado al trabajador.\n## PREGUNTAS PARA EL CLIENTE\n- [razonamiento estratégico] ¿En qué fecha exacta ocurrió la falta y quién la presenció?\n- [razonamiento estratégico] ¿Se entregó al trabajador el aviso por escrito con la causa del despido?\n- [razonamiento estratégico] ¿Existen registros de asistencia, correos o videos de ese día?\n## TEMAS A REVISAR\n- [razonamiento estratégico] Confirmar el plazo de prescripción para la acción del trabajador.\n- [razonamiento estratégico] Reunir recibos de nómina y el contrato individual de trabajo.","citations":[{"cite_id":"MX-FED-LFT-ART47-FRACII-v2026.10.01","citation_string":"Ley Federal del Trabajo, art. 47, fracc. II"},{"cite_id":"MX-FED-LFT-ART48-v2026.10.01","citation_string":"Ley Federal del Trabajo, art. 48"}],"material":{"conversations":2,"notes":1,"saved_sources":1,"sources":2,"material_chars":3000}},
  // ADR-059: one impact note of the matter
  "matters/0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b/impact": [{ id: "6a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d", matter_id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", created_at: "2026-11-28T21:00:00Z", created_by_name: "Ana", language: "es", model_profile: "gemma", cite_id: "MX-FED-LFT-ART47-FRACII-v2026.05.14", current_cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", change: "amended", published_on: "2026-10-01", status: "answered", content: "## QUÉ CAMBIÓ\n- La fracción II ahora exige que la falta ocurra durante las labores [cite: MX-FED-LFT-ART47-FRACII-v2026.10.01].\n## QUÉ REVISAR EN EL ASUNTO\n- [razonamiento estratégico] Revise si la conducta atribuida ocurrió durante la jornada.", refusal_reason: null, citations: [{ cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01", citation_string: "Ley Federal del Trabajo, art. 47, fracc. II" }] }],
  "reforms/alerts": [{ where: "matter_source", target_id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", target_title: "Pérez vs. ACME", kind: null, matter_id: "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", cite_id: "MX-FED-LFT-ART47-FRACII-v2026.05.14", citation_string: "Ley Federal del Trabajo, art. 47, fracc. II", change: "amended", published_on: "2026-10-01", current_cite_id: "MX-FED-LFT-ART47-FRACII-v2026.10.01" }],
};
// ADR-094: the case's answer is in the review sample and not graded yet; the research answer was graded
const REVIEWED = { faithful: "yes", applicable: "yes", complete: "partial", note: "Falta el art. 48.", updated_at: "2026-11-30T10:00:00Z" };
STUBS[`conversations/${CASE_ID}/reviews/${RECEIPT_RID}`] = { review: null, invited: true };
STUBS[`conversations/${RESEARCH_ID}/reviews/${RESEARCH_RID}`] = { review: REVIEWED, invited: false };
STUBS["reviews/mine"] = [];
const POSTS = {
  [`conversations/${CASE_ID}/reviews/${RECEIPT_RID}`]: { review: { ...REVIEWED, complete: "no", note: "" }, invited: true },
  "lan/pair": { link: "http://192.168.1.10:3180/pair?code=EXAMPLEcode", expires: "2026-11-30T12:10:00Z", qr_svg: '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="#111"/></svg>' },
  "firm/users": { user: { id: "u3", email: "lucia@demo.local", display_name: "Lucía", role: "member", status: "active", preferred_language: "es-MX" }, password: "Ejemplo-Contrasena-1" },
  verify: { report_id: "r1", title: "Demanda", summary: { total: 3, vigente: 1, no_vigente: 1, fuera_del_corpus: 1, quote_coincide: 1 }, text: null, warnings: [], findings: [
    { ref: "art. 47, fracc. II, Ley Federal del Trabajo", official_id: "LFT", status: "vigente", quote: "coincide", cite_ids: ["MX-FED-LFT-ART47-FRACII-v2026.10.01"], citation_string: "Ley Federal del Trabajo, art. 47, fracc. II", reform: null, span: [17, 37], inferred: false },
    { ref: "art. 49, Ley Federal del Trabajo", official_id: "LFT", status: "no_vigente", quote: null, cite_ids: [], citation_string: null, reform: { change: "removed", published_on: "2026-10-01" }, span: [120, 131], inferred: true },
    { ref: "art. 21, Ley del Seguro Social", official_id: null, status: "fuera_del_corpus", quote: null, cite_ids: [], citation_string: null, reform: null, span: [200, 211], inferred: false }] },
};
await context.route("**/api/v1/**", (route) => {
  const path = new URL(route.request().url()).pathname.replace(/^\/api\/v1\//, "");
  const method = route.request().method();
  if (method === "GET" && path in STUBS) return route.fulfill({ json: STUBS[path] });
  if (method === "POST" && path in POSTS) return route.fulfill({ json: POSTS[path] });
  return route.fulfill({ status: 503, json: { detail: "service unavailable", code: "api_down" } });
});
const page = await context.newPage();

const external = [];
const cspErrors = [];
const consoleErrors = [];
page.on("request", (r) => {
  const u = new URL(r.url());
  if (!["localhost", "127.0.0.1"].includes(u.hostname) && u.protocol.startsWith("http")) external.push(r.url());
});
page.on("console", (m) => {
  if (m.type() === "error") consoleErrors.push(m.text());
  if (/Content Security Policy/i.test(m.text())) cspErrors.push(m.text());
});
page.on("pageerror", (e) => consoleErrors.push(String(e)));

// ---- home, default locale ------------------------------------------------------------------
await page.goto(`${BASE}/`);
const welcome = () => page.locator(".welcome h2").innerText();
await page.locator(".mesa").waitFor();
check("the start page is one box with three modes, in es-MX by default (Brand.md 11.2)", (await page.locator(".mesa-mode").count()) === 3 && (await page.locator("h1").innerText()).includes("resolver hoy"));
check("the start page says it answers only from the loaded laws", (await page.locator(".home-trust").innerText()).includes("cita cada fuente"));
// `.recent` renders its title at once and the empty message only after the request resolves: wait
// for the message, or a slow runner reads the section before it is there (failed on CI only).
check("recent work says when there is none yet", await page.locator(".recent", { hasText: "trabajo reciente" }).waitFor({ timeout: 10_000 }).then(() => true, () => false));
check("an amendment that touches the user's work raises a banner on the start page", (await page.locator(".alert-banner").innerText()).includes("1 citas"));
check("html lang is es-MX", (await page.getAttribute("html", "lang")) === "es-MX");
// Brand.md 12.3: six plain-language situations; matter and model folded under "Más opciones"
check("the start page offers six situations in plain words", (await page.locator(".situation").count()) === 6 && (await page.locator(".situations").innerText()).includes("Revisar un escrito antes de presentarlo"));
{
  const more = page.getByRole("button", { name: /Más opciones/ });
  check("matter and model are folded under 'Más opciones'", (await more.getAttribute("aria-expanded")) === "false" && !(await page.locator(".mesa-more-panel").isVisible()));
  await more.click();
  check("'Más opciones' unfolds them", (await more.getAttribute("aria-expanded")) === "true" && (await page.locator(".mesa-more-panel").isVisible()));
  await more.click();
}
await page.getByLabel("Preparar un caso").check();
check("the box relabels itself for the chosen mode", (await page.locator(".mesa-label").innerText()) === "Hechos del caso");
await page.getByLabel("Hechos del caso").fill("La trabajadora fue despedida sin aviso escrito.");
await page.getByRole("button", { name: "Preparar el caso →" }).click();
await page.waitForURL(/\/argumentar$/);
await page.locator(".case-form").waitFor();
check("the case facts written on the start page prefill the case form (never the URL)", (await page.getByLabel("Hechos", { exact: true }).inputValue()).includes("sin aviso escrito") && !page.url().includes("aviso"));
await page.goto(`${BASE}/conversar`);
await page.locator(".welcome").waitFor();
check("a workspace opens with its welcome", (await welcome()).includes("consultar") && (await page.locator("h1").innerText()) === "Conversar");
check("exactly one h1 on the workspace", (await page.locator("h1").count()) === 1);

// ---- minimal configuration (non-technical users) ------------------------------------------------
// a <select> inside its <label> adds the chosen option to its accessible name: find it by the label text
const stateSelect = page.locator("label.field").filter({ has: page.locator("span", { hasText: /^Estado$/ }) }).locator("select");
check("the scope starts as one line with a default, selectors folded", (await page.locator(".scope-current").innerText()).includes("Federal (México)") && !(await stateSelect.isVisible()));
await page.getByRole("button", { name: "Cambiar" }).click();
check("'Cambiar' unfolds the selectors and says so (aria-expanded)", (await stateSelect.isVisible()) && (await page.getByRole("button", { name: "Listo" }).getAttribute("aria-expanded")) === "true");
check("the profile and vigencia options explain themselves", (await page.locator(".scope-picker").innerText()).includes("no amplía ni restringe"));
await page.getByRole("button", { name: "Listo" }).click();
const example = page.locator(".example").first();
const exampleText = await example.innerText();
await example.click();
await page.waitForFunction(() => (document.querySelector(".composer textarea")?.value ?? "").length > 0, null, { timeout: 5000 }).catch(() => {});
const filled = await page.locator(".composer textarea").inputValue();
check("an example fills the composer (and sends nothing)", filled.trim() === exampleText.trim() && (await page.locator(".turn").count()) === 0, JSON.stringify(filled.slice(0, 40)));
check("the composer moves the focus to itself and tells the shortcut", (await page.evaluate(() => document.activeElement?.tagName)) === "TEXTAREA" && (await page.locator(".composer").innerText()).includes("Ctrl + Enter"));
await page.getByLabel("Mensaje").fill("");

// ---- the three workspaces (ADR-016, Brand.md 8) ----------------------------------------------
const nav = page.getByRole("navigation", { name: "Secciones" });
{
  // Brand.md 12.2: five entries; the Boletín entry also carries the count of reform alerts
  const names = (await nav.getByRole("link").allInnerTexts()).map((x) => x.replace(/\s*\d[\s\S]*$/, "").trim());
  check("the side rail holds five entries (Brand.md 12.2)", names.join("|") === "Inicio|Mis asuntos|Boletín|Biblioteca|Revisar un escrito", names.join("|"));
}
check("a workspace counts as Inicio in the rail", (await nav.getByRole("link", { name: "Inicio" }).getAttribute("aria-current")) === "page");
check("the Boletín entry says how many reforms affect the work", (await nav.getByRole("link", { name: /Boletín/ }).innerText()).includes("1 reforma afecta su trabajo"));
check("an empty history says so", (await page.locator(".history").innerText()).includes("Aún no hay conversaciones"));
await page.goto(`${BASE}/investigacion`);
await page.waitForURL(/\/investigacion$/);
await page.locator("h1", { hasText: "Investigación" }).waitFor();
await page.getByRole("button", { name: "Investigar" }).waitFor({ timeout: 10_000 }).catch(() => {}); // the welcome renders after the catalogs load
check("Investigación renders its own page", (await page.locator("h1").innerText()) === "Investigación" && (await page.getByRole("button", { name: "Investigar" }).count()) === 1);
await page.goto(`${BASE}/argumentar`);
await page.waitForURL(/\/argumentar$/);
await page.locator(".case-form").waitFor();
check("Argumentar opens the new-case form with the closed list of sides", (await page.getByLabel("Parte que representa").locator("option").count()) === 5);
check("a case cannot be created without facts", await page.getByRole("button", { name: "Crear caso" }).isDisabled());
const histToggle = page.getByRole("button", { name: "Ocultar historial" });
await histToggle.click();
check("the history can be hidden", (await page.getByRole("button", { name: "Mostrar historial" }).getAttribute("aria-expanded")) === "false" && !(await page.locator(".history").isVisible()));
await page.getByRole("button", { name: "Mostrar historial" }).click();
check("a new case can be kept in a matter (optional)", (await page.getByLabel("Asunto").locator("option").allInnerTexts()).join("|") === "Sin asunto|Pérez vs. ACME · EXP-12");

// ---- the tools (Brand.md 9): Leyes, Verificar, Asuntos, Reformas ---------------------------
await nav.getByRole("link", { name: "Biblioteca" }).click();
await page.waitForURL(/\/leyes/);
await page.locator(".toc").first().waitFor();
check("Leyes lists the loaded laws and the last recorded amendment, as dates in words (Brand.md 12.7)", (await page.locator(".laws-nav").innerText()).includes("Vigente desde el 1 de octubre de 2026") && (await page.locator(".laws-nav").innerText()).includes("1 de octubre de 2026") && !(await page.locator(".laws-nav").innerText()).includes("2026.10.01"));
await page.locator(".toc summary", { hasText: "TITULO SEGUNDO" }).click();
await page.locator(".toc summary", { hasText: "CAPITULO IV" }).click();
await page.locator(".toc-leaf", { hasText: "Artículo 47" }).click();
await page.locator("#law-node-title").waitFor();
check("an article opens with its location, its text as legal text and the focus on its title",
  (await page.locator(".trail").innerText()).includes("CAPITULO IV") && (await page.locator(".law-text").getAttribute("lang")) === "es"
  && (await page.evaluate(() => document.activeElement?.id)) === "law-node-title");
check("a citable part shows its amendment with text, not colour alone", (await page.locator(".citable").innerText()).includes("Reformada"));
await page.getByRole("button", { name: "Comparar con versiones anteriores" }).click();
await page.locator(".law-diff").waitFor();
check("the comparison marks what the amendment added (<ins>) and removed (<del>)", (await page.locator(".law-diff ins").count()) > 0 && (await page.locator(".law-diff del").count()) > 0);
check("the URL keeps the law and the article (shareable, survives reload)", page.url().includes("ley=LFT") && page.url().includes("p=d.tsegundo.civ.art47"));
// Brand.md 12.2: the command bar opens an article from "art 48 LFT" (Ctrl K focuses it)
await page.keyboard.press("Control+k");
check("Ctrl K focuses the command bar", (await page.evaluate(() => document.activeElement?.getAttribute("role"))) === "combobox");
await page.keyboard.type("art 48 lft");
await page.getByRole("option", { name: /Ley Federal del Trabajo, art\. 48/ }).waitFor();
check("the command bar lists the article, the actions and nothing it has not found", (await page.getByRole("listbox").innerText()).includes("Preguntar: «art 48 lft»"));
await page.keyboard.press("Enter");
await page.waitForURL(/ley=LFT&art=48/);
await page.locator("#law-node-title").waitFor();
check("Enter on the article opens Leyes at that article", page.url().includes("art=48"));
await nav.getByRole("link", { name: "Revisar un escrito" }).click();
await page.waitForURL(/\/verificar/);
check("Verificar promises the brief is not stored", (await page.locator(".verify-form").innerText()).includes("El escrito no se guarda"));
await page.getByRole("button", { name: "Cargar un texto de ejemplo" }).click();
await page.getByRole("button", { name: "Verificar", exact: true }).click();
await page.locator(".findings").waitFor();
const findingsText = await page.locator(".findings").innerText();
check("each finding says its status in words (Vigente / No vigente / Ley no cargada)", ["Vigente", "No vigente", "Ley no cargada"].every((x) => findingsText.includes(x)));
check("a law taken from context is flagged for the lawyer to confirm", findingsText.includes("Confírmelo"));
check("the result receives the focus", (await page.evaluate(() => document.activeElement?.id)) === "verify-result");
await page.getByLabel("Subir un PDF").focus();
await page.keyboard.press("ArrowLeft");
check("the input mode is a radio group operable with the arrow keys", await page.getByLabel("Pegar el texto").isChecked());
await nav.getByRole("link", { name: "Mis asuntos" }).click();
await page.waitForURL(/\/asuntos/);
await page.locator(".matter-card").first().click();
await page.locator("#matter-title").waitFor();
check("work starts inside the matter from its own links", (await page.getByRole("link", { name: "Nueva en Conversar" }).getAttribute("href")).includes("matter="));
check("a matter opens as a case file: a cover and divider tabs (Brand.md 12.5)", (await page.getByRole("tab").count()) === 5 && (await page.getByRole("tab", { selected: true }).innerText()).startsWith("Trabajo"));
await page.getByRole("tab", { name: /Ley citada/ }).click();
check("a matter shows its saved sources with the amendment badge", (await page.locator("#matter-tab-sources").innerText()).includes("Reformada"));
await page.getByRole("tab", { name: /Personas/ }).click();
check("the owner can add a colleague of the firm (closed list)", (await page.getByLabel("Agregar a un colega del despacho").locator("option").count()) === 2);
await page.keyboard.press("ArrowLeft");
check("the matter tabs move with the arrow keys", (await page.getByRole("tab", { selected: true }).innerText()).startsWith("Hoja clave"));
await page.goto(`${BASE}/reformas`);
await page.locator(".alert-list").waitFor();
check("Reformas lists the affected work and every source check", (await page.locator(".alert-list").innerText()).includes("Pérez vs. ACME") && (await page.locator(".checks tbody tr").count()) === 2);
await page.goto(`${BASE}/noticias`);
await page.locator(".news-list").waitFor();
check("Noticias lists the feed with its kind, source and why it is there", (await page.locator(".news-item").count()) === 3 && (await page.locator(".news-list").innerText()).includes("Por qué aparece"));
check("an external news link opens without a referrer", (await page.locator('.news-item a[href^="https://"]').evaluateAll((as) => as.every((a) => a.rel.includes("noreferrer") && a.target === "_blank"))));
await page.getByRole("button", { name: "Prensa" }).click();
check("the news filter shows only the chosen kind", (await page.locator(".news-item").count()) === 1);
check("a refused news source is said in words", (await page.locator("table.checks").innerText()).includes("La fuente rechazó la lectura"));
// ADR-082: Mexico and the United States are separate feeds
const countries = page.getByRole("group", { name: "País" });
check("Noticias opens on Mexico, and each country says how many items it has", (await countries.getByRole("button", { pressed: true }).innerText()).startsWith("México") && (await countries.innerText()).includes("Estados Unidos (2)"));
check("the Mexican feed lists no United States source", !(await page.locator("table.checks").innerText()).includes("Federal Register"));
await page.getByRole("button", { name: "Todas" }).click();
await countries.getByRole("button", { name: /Estados Unidos/ }).click();
check("the United States feed shows only its items, and the link remembers it", (await page.locator(".news-item").count()) === 2 && page.url().endsWith("/noticias?pais=us") && (await page.locator(".news-list").innerText()).includes("Regla federal"));
check("an English title and summary are marked as English", (await page.locator('.news-item h2[lang="en"]').count()) === 2 && (await page.locator('.news-excerpt[lang="en"]').count()) === 1);
check("the United States feed lists only its own sources", (await page.locator("table.checks tbody tr").count()) === 1 && (await page.locator("table.checks").innerText()).includes("Federal Register"));
await axe("Noticias, United States feed");
await page.goto(`${BASE}/noticias?pais=us`);
await page.locator(".news-list").waitFor();
check("a link to the United States feed opens it", (await page.getByRole("group", { name: "País" }).getByRole("button", { pressed: true }).innerText()).startsWith("Estados Unidos"));
await page.goto(`${BASE}/asuntos?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b`);
await page.getByRole("tab", { name: /Hoja clave/ }).click();
await page.locator(".sheet-latest").waitFor();
check("a matter offers its key-points sheet and links the latest one", (await page.locator(".sheet-section").innerText()).includes("Generar hoja de puntos clave") && (await page.getByRole("link", { name: "Abrir para imprimir o guardar en PDF" }).count()) === 1);
await page.goto(`${BASE}/asuntos/hoja?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b&h=5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b`);
await page.locator(".sheet").waitFor();
check("the sheet shows its four sections, numbered citations and the cited sources", (await page.locator(".sheet-block").count()) === 4 && (await page.locator(".sheet-cite").first().innerText()) === "[1]" && (await page.locator(".sheet-foot ol li").count()) === 2);
check("reasoning lines are marked, never styled as citations", (await page.locator(".sheet-reasoning").count()) === 6 && (await page.locator(".sheet-reasoning .sheet-cite").count()) === 0);
{
  const pdf = await page.pdf({ format: "Letter", printBackground: false });
  const pages = (Buffer.from(pdf).toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
  check("the sheet prints on ONE letter page", pages === 1, `${pages} pages`);
}
await page.goto(`${BASE}/conversar`);

// Language, theme and sign-out live in the "Ajustes" side panel (Brand.md 10): open it, choose, close.
async function pick(option) {
  await page.getByRole("button", { name: /^(Ajustes|Settings)$/ }).click();
  await page.locator("dialog.settings-dialog[open]").waitFor();
  await page.locator("dialog.settings-dialog").getByRole("button", { name: option, exact: true }).click();
  await page.keyboard.press("Escape");
  await page.locator("dialog.settings-dialog[open]").waitFor({ state: "detached" }).catch(() => {});
}

// ---- language toggle without reload ---------------------------------------------------------
await page.evaluate(() => {
  window.__marker = "same-document";
});
let navigations = 0;
page.on("framenavigated", () => navigations++);
await pick("English");
await page.waitForFunction(() => document.documentElement.lang === "en-US");
check("language switches to en-US in place", (await welcome()).includes("look up") && (await page.locator("h1").innerText()) === "Chat");
check("no reload happened (document marker and navigation count)", (await page.evaluate(() => window.__marker)) === "same-document" && navigations === 0);
check("footer disclaimer follows the language", (await page.locator("footer").innerText()).includes("Research tool"));
await page.getByRole("button", { name: "Settings" }).click();
check("aria-pressed reflects the active language (and the panel follows the language)", (await page.locator("dialog.settings-dialog").getByRole("button", { name: "English" }).getAttribute("aria-pressed")) === "true");
await page.keyboard.press("Escape");
await page.reload();
check("locale persists across reload (cookie)", (await page.getAttribute("html", "lang")) === "en-US" && (await welcome()).includes("look up"));
await pick("Español");
await page.waitForFunction(() => document.documentElement.lang === "es-MX");

// ---- theme ------------------------------------------------------------------------------------
const bgOf = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
const light = await bgOf();
await pick("Oscuro");
await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
const dark = await bgOf();
check("dark theme changes the page background to the Brand.md token", light === "rgb(244, 246, 249)" && dark === "rgb(6, 26, 47)", `${light} -> ${dark}`);
await page.reload();
check("theme persists across reload without a flash (SSR from cookie)", (await page.getAttribute("html", "data-theme")) === "dark");
await pick("Claro");

// ---- fonts ------------------------------------------------------------------------------------
const fonts = await page.evaluate(async () => {
  await document.fonts.ready;
  return [...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family.replaceAll('"', ""));
});
check("self-hosted OPB fonts actually load (Plus Jakarta Sans for UI, Fraunces for titles)", fonts.includes("Plus Jakarta Sans") && fonts.includes("Fraunces"), fonts.join(", "));

// ---- keyboard and focus -----------------------------------------------------------------------
await page.goto(`${BASE}/conversar`);
await page.keyboard.press("Tab");
check("first Tab reaches the skip link", await page.evaluate(() => document.activeElement?.classList.contains("skip-link")));
const skipVisible = await page.evaluate(() => document.activeElement.getBoundingClientRect().top >= 0);
check("skip link is visible when focused", skipVisible);
const outline = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle + " " + getComputedStyle(document.activeElement).outlineWidth);
check("focused control has a visible outline", outline.startsWith("solid") && outline.endsWith("2px"), outline);
const tabStops = [];
for (let i = 0; i < 14; i++) { // wordmark, home, 3 workspaces, 7 tools, settings (+ slack)
  await page.keyboard.press("Tab");
  tabStops.push(await page.evaluate(() => document.activeElement?.textContent?.trim()));
}
check("the settings button is reachable by keyboard from the side rail", tabStops.includes("Ajustes"), tabStops.slice(0, 14).join(" | "));
await page.getByRole("button", { name: "Ajustes" }).focus();
await page.keyboard.press("Enter");
await page.locator("dialog.settings-dialog[open]").waitFor();
const inPanel = [];
for (let i = 0; i < 8; i++) {
  inPanel.push(await page.evaluate(() => document.activeElement?.textContent?.trim()));
  await page.keyboard.press("Tab");
}
check("the settings panel holds every option and keeps the focus inside (native dialog)", ["Español", "English", "Sistema", "Claro", "Oscuro"].every((n) => inPanel.includes(n)), inPanel.join(" | "));
await page.locator("dialog.settings-dialog").getByRole("button", { name: "English" }).focus();
await page.keyboard.press("Enter");
check("a toggle can be activated with the keyboard", (await page.getAttribute("html", "lang")) === "en-US");
await page.keyboard.press("Escape");
check("Escape closes the settings panel", (await page.locator("dialog.settings-dialog[open]").count()) === 0);
await pick("Español");

// ---- every control is reachable with the keyboard alone ---------------------------------------
async function tabReachesEverything(path, label) {
  await page.goto(`${BASE}${path}`);
  await page.locator("main h1").waitFor();
  await page.waitForTimeout(300);
  const total = await page.evaluate(() => {
    // a radio group is ONE Tab stop (arrows move inside it): only its checked radio is counted
    const els = [...document.querySelectorAll("a[href], button:not([disabled]), input:not([disabled]):not([type='radio']:not(:checked)), select:not([disabled]), textarea:not([disabled]), summary, [tabindex='0']")]
      .filter((e) => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden" && e.tabIndex >= 0); // a tablist's inactive tabs are reached with the arrows (roving tabindex)
    els.forEach((e, i) => e.setAttribute("data-kb", String(i)));
    return els.length;
  });
  const seen = new Set();
  for (let i = 0; i < total + 15; i++) {
    await page.keyboard.press("Tab");
    const k = await page.evaluate(() => document.activeElement?.getAttribute("data-kb"));
    if (k !== null && k !== undefined) seen.add(k);
  }
  check(`keyboard: every control on ${label} is reachable with Tab`, seen.size === total, `${seen.size}/${total}`);
}
await tabReachesEverything("/", "the start page");
await tabReachesEverything("/conversar", "Conversar");
await tabReachesEverything("/investigacion", "Investigación");
await tabReachesEverything("/argumentar", "Argumentar");
await tabReachesEverything(`/argumentar?c=${CASE_ID}`, "Argumentar (a debated case)");
await tabReachesEverything("/leyes?ley=LFT&p=d.tsegundo.civ.art47", "Leyes");
await tabReachesEverything("/verificar", "Verificar");
await tabReachesEverything("/comparar", "Comparar");
await tabReachesEverything(`/comparar?run=${RUN_ID}`, "Comparar (an earlier run)");
await tabReachesEverything(`/asuntos?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b`, "Asuntos");
await tabReachesEverything("/reformas", "Reformas");
await tabReachesEverything("/noticias", "Noticias");
await tabReachesEverything("/asuntos/hoja?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b&h=5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b", "the key-points sheet");
await page.goto(`${BASE}/conversar`);

// ---- phone width: the rail becomes a band that stays small, settings behind one button (11.1) --
await page.setViewportSize({ width: 390, height: 844 });
await page.goto(`${BASE}/conversar`);
await page.locator(".welcome").waitFor();
const barHeight = await page.locator(".app-nav").evaluate((e) => e.getBoundingClientRect().height);
check("on a phone the navigation band takes less than a third of the screen", barHeight < 844 / 3, `${Math.round(barHeight)}px`);
check("on a phone the history starts closed", (await page.getByRole("button", { name: "Mostrar historial" }).count()) === 1);
const settings = page.getByRole("button", { name: "Ajustes" });
check("on a phone language and theme stay behind 'Ajustes'", !(await page.getByRole("button", { name: "English" }).isVisible()));
await settings.click();
check("'Ajustes' reveals them", await page.getByRole("button", { name: "English" }).isVisible());
await page.addScriptTag({ content: axeSource });
const phoneAxe = await page.evaluate(async () => await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa", "best-practice"] }));
check("axe: no violations at phone width", phoneAxe.violations.length === 0, phoneAxe.violations.map((v) => `${v.id}(${v.nodes.length})`).join(", "));
const sideways = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
check("no sideways scrolling at phone width", !sideways);
await page.setViewportSize({ width: 1280, height: 800 });
await page.goto(`${BASE}/conversar`);

// ---- target size (WCAG 2.5.5 as per Brand.md section 6: >= 44px) ---------------------------
// A checkbox's target is its wrapping <label> (clicking it toggles the box), so measure that.
const small = await page.evaluate(() => [...document.querySelectorAll("button, a.wordmark, input")].filter((e) => !e.closest(".answer")) /* inline citations: WCAG 2.5.8 inline exception (Brand.md 10) */.map((e) => [e.textContent?.trim() || e.name || e.type, ((e.type === "checkbox" || e.type === "radio") && e.closest("label") ? e.closest("label") : e).getBoundingClientRect()]).filter(([, r]) => r.height < 44 && r.width > 0).map(([n, r]) => `${n}:${Math.round(r.height)}px`));
check("interactive controls are at least 44px tall", small.length === 0, small.join(", "));

// ---- axe, both themes and both pages ---------------------------------------------------------
async function axe(label) {
  await page.addScriptTag({ content: axeSource });
  const r = await page.evaluate(async () => await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa", "best-practice"] }));
  check(`axe: no violations on ${label}`, r.violations.length === 0, r.violations.map((v) => `${v.id}(${v.nodes.length})`).join(", "));
}
await page.goto(`${BASE}/`);
await axe("start page (light)");
for (const p of ["conversar", "investigacion", "argumentar"]) {
  await page.goto(`${BASE}/${p}`);
  await page.locator(".welcome").waitFor();
  await axe(`${p} (light)`);
  await pick("Oscuro");
  await axe(`${p} (dark)`);
  await pick("Claro");
}
for (const [p, ready] of [["leyes?ley=LFT&p=d.tsegundo.civ.art47", "#law-node-title"], ["verificar", ".verify-form"], ["comparar", ".compare-form"], [`argumentar?c=${CASE_ID}`, ".thread"], [`comparar?run=${RUN_ID}`, "#compare-result"], ["documentos", ".file-list"], ["asuntos?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b", "#matter-title"], ["reformas", ".alert-list"], ["noticias", ".news-list"], ["dispositivos", "#lan-devices"], ["usuarios", "#firm-users-list"], ["asuntos/hoja?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b&h=5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b", ".sheet"]]) {
  await page.goto(`${BASE}/${p}`);
  await page.locator(ready).waitFor();
  await axe(`${p.split("?")[0]} (light)`);
  await pick("Oscuro");
  await axe(`${p.split("?")[0]} (dark)`);
  await pick("Claro");
}
await page.goto(`${BASE}/login`);
check("the entry page says what the product proves before asking for the password (Brand.md 12.1)", (await page.locator(".login-pitch").innerText()).includes("se puede comprobar") && (await page.locator(".login-proofs li").count()) === 3);
await axe("login (light)");
await pick("Oscuro");
await axe("login (dark)");
await pick("Sistema");

// ---- reform-impact notes (ADR-059, Brand.md 9.13) ------------------------------------------------
await page.goto(`${BASE}/reformas`);
await page.locator(".alert-list").waitFor();
check("Reformas: an alert of a matter offers an impact note", (await page.locator(".alert-item").first().getByRole("button", { name: "Redactar nota de impacto" }).count()) === 1);
await page.goto(`${BASE}/asuntos?m=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b`);
await page.getByRole("tab", { name: /Hoja clave/ }).click(); // Brand.md 12.5: impact notes live in this tab
await page.locator("#matter-impact").waitFor();
const impact = await page.locator(".impact-section").innerText();
check("Asuntos: an impact note says it is the assistant's draft and cites the current text", impact.includes("Borrador del asistente") && impact.includes("QUÉ CAMBIÓ") && impact.includes("durante las labores"));
await page.locator(".impact-note").first().getByRole("button", { name: "Eliminar" }).click();
check("Asuntos: deleting an impact note asks first", (await page.locator(".impact-note").first().innerText()).includes("¿Eliminar esta nota de impacto?"));
await page.locator(".impact-note").first().getByRole("button", { name: "Conservar" }).click();

// ---- links to the law and the matter's search (ADR-085/086, Brand.md 9.14) ----------------------------
await page.getByRole("tab", { name: /Ley citada/ }).click();
const links = await page.locator("section", { has: page.locator("#matter-links") }).innerText();
check("Asuntos: a document's paragraph is shown linked to its article, with the lawyer's note", links.includes("«Carta de despido», párr. 2") && links.includes("Ley Federal del Trabajo, art. 47, fracc. II") && links.includes("La carta invoca falta de probidad."));
check("Asuntos: a linked article amended since says so and opens the text in force", links.includes("El artículo vinculado cambió") && (await page.getByRole("button", { name: "Ver el texto vigente" }).count()) >= 1);
await page.getByRole("tab", { name: /Trabajo/ }).click();
await page.getByRole("searchbox", { name: "Buscar en los documentos, notas, vínculos, fuentes y conversaciones del asunto" }).fill("probidad");
await page.getByRole("button", { name: "Buscar", exact: true }).click();
await page.locator(".search-hits").waitFor();
check("Asuntos: the search lists each hit with its kind and marks the words found", (await page.locator(".search-hit").count()) === 2 && (await page.locator(".search-snippet mark").first().innerText()) === "probidad" && (await page.locator(".search-hits").innerText()).includes("Vínculo"));
check("Asuntos: no control character reaches the page", !(await page.locator(".search-hits").innerText()).match(/[]/));
await axe("a matter with its links and search results");

// ---- the administrator's pages and one search over every matter (ADR-088/089/090) ------------------
await page.goto(`${BASE}/asuntos`);
await page.getByRole("searchbox", { name: "Buscar en los documentos, notas, vínculos, fuentes y conversaciones de todos sus asuntos" }).fill("probidad");
await page.getByRole("button", { name: "Buscar", exact: true }).click();
await page.locator(".search-hits").waitFor();
check("Asuntos: one search over every matter says which matter each hit is in and opens it", (await page.locator(".search-hits").innerText()).includes("en «Pérez vs. ACME»") && (await page.getByRole("link", { name: "Abrir el asunto" }).count()) === 1);
await page.route("**/api/v1/me", (route) => route.fulfill({ json: { email: "e2e@demo.local", display_name: "E2E", role: "admin", preferred_language: "es-MX" } }));
await page.goto(`${BASE}/conversar`);
await page.getByRole("button", { name: "Ajustes" }).click();
await page.getByRole("link", { name: "Usuarios del despacho" }).waitFor();
check("Ajustes: the administrator sees the firm's administration pages", (await page.getByRole("link", { name: "Dispositivos en la red local" }).count()) === 1);
await page.unroute("**/api/v1/me");
await page.keyboard.press("Escape");
await page.goto(`${BASE}/dispositivos`);
await page.locator("#lan-devices").waitFor();
const lan = await page.locator(".tool-page").innerText();
check("Dispositivos: LAN mode's address and the paired devices are listed", lan.includes("http://192.168.1.10:3180") && lan.includes("iPhone"));
await page.getByRole("button", { name: "Emparejar un dispositivo" }).click();
await page.getByRole("img", { name: "Código QR para emparejar un dispositivo" }).waitFor();
check("Dispositivos: pairing shows a QR and a link that works once", (await page.locator(".pairing").innerText()).includes("Sirve una sola vez"));
await page.getByRole("button", { name: "Quitar" }).click();
check("Dispositivos: removing a device asks first", (await page.locator(".tool-page").innerText()).includes("¿Quitar este dispositivo?"));
await page.goto(`${BASE}/usuarios`);
await page.locator("#firm-users-list").waitFor();
const users = await page.locator(".tool-page").innerText();
check("Usuarios: the plan's seats and each user's role are shown; only members can be disabled", users.includes("2 de 10 lugares ocupados") && (await page.getByRole("button", { name: "Deshabilitar" }).count()) === 1);
await page.getByLabel("Nombre").fill("Lucía");
await page.getByLabel("Correo").fill("lucia@demo.local");
await page.getByRole("button", { name: "Dar de alta", exact: true }).click();
await page.locator(".password-once").waitFor();
check("Usuarios: a new member's password is shown once, to hand over in person", (await page.locator(".password-once").innerText()).includes("Ejemplo-Contrasena-1") && (await page.locator(".password-once").innerText()).includes("no se vuelve a mostrar"));
await page.goto(`${BASE}/documentos`);
await page.locator(".file-list").waitFor();
const groups = await page.locator("select optgroup").evaluateAll((g) => g.map((x) => x.label));
check("Documentos: the document types are grouped by area of practice", ["General", "Laboral", "Familiar y estado civil", "Penal", "Mercantil"].every((g) => groups.includes(g)));
check("Documentos: a dismissal letter has its own type", (await page.locator('select option[value="carta_despido"]').count()) === 1);

// ---- automatic debate rounds (ADR-058, Brand.md 9.12) ----------------------------------------------
await page.goto(`${BASE}/argumentar?c=${CASE_ID}`);
await page.locator(".thread").waitFor();
const thread = await page.locator(".thread").innerText();
check("Argumentar: each debate step says its round", thread.includes("Ronda 1 · Ataque de la contraparte") && thread.includes("Ronda 1 · Argumento fortalecido"));
check("Argumentar: round 2's attack says it attacks round 1's strengthened argument", thread.includes("Ronda 2 · Ataque al argumento fortalecido de la ronda 1"));
check("Argumentar: the user's argument appears once, as theirs", (await page.locator(".turn-user").count()) === 1);
// Brand.md 12.4/12.6: each answer carries its own sources in its margin; the opposing counsel has its own voice
check("an answer shows the sources it cites in its margin", (await page.locator(".memo-margin").count()) >= 1 && (await page.locator(".memo-margin").first().innerText()).includes("Ley Federal del Trabajo"));
check("the opposing counsel's answer is marked by shape and label, not colour alone", (await page.locator('.round-answer[data-action="attack"] .round-label').first().innerText()).includes("Ataque de la contraparte"));
const note = await page.locator(".tool-page, main").first().innerText();
check("Argumentar: a debate that stopped says after how many rounds and which step had no support", note.includes("El debate se detuvo tras 1 de 2 rondas.") && note.includes("La ronda 2 (Ataque de la contraparte) no tuvo respaldo"));
// ADR-081 (Brand.md 11.3): the verification receipt opens under a stored answer
// Brand.md 12.4: the verification strip IS the button ("✓ N de N citas comprobadas · ¿Por qué confiar?")
const openReceipt = page.getByRole("button", { name: /¿Por qué confiar\?/ });
check("Receipt: only answers with a stored request offer it, from their verification strip", (await openReceipt.count()) === 1 && (await openReceipt.innerText()).includes("1 de 1 cita comprobada"));
await openReceipt.click();
const receipt = page.locator(".receipt-panel");
await receipt.getByText("Lo que el código no verifica").waitFor();
const rtext = await receipt.innerText();
check("Receipt: it opens, says what code re-checks now and what it does NOT verify", (await openReceipt.getAttribute("aria-expanded")) === "true" && rtext.includes("1 de 1 citas existen en el corpus") && rtext.includes("Que cada paráfrasis diga lo mismo que su fuente."));
check("Receipt: a source amended after the answer is a notice naming the text in force", (await receipt.locator(".reform-notice").innerText()).includes("reformado después de la respuesta; texto vigente: Ley Federal del Trabajo, art. 47, fracc. XV (2026.12.01)"));
await axe("a case with its verification receipt open");
// ADR-094 (Brand.md 12.8): an answer of the random sample asks the lawyer to grade it; three closed questions
check("Review: an answer in the sample asks to be graded", (await page.locator(".review-invite").innerText()).includes("muestra al azar"));
await page.getByRole("button", { name: "Calificar esta respuesta" }).click();
check("Review: three closed questions, each Sí / En parte / No", (await page.locator(".review-question").count()) === 3 && (await page.locator(".review-question").first().getByRole("radio").count()) === 3);
check("Review: it cannot be saved until every question is answered", await page.getByRole("button", { name: "Guardar calificación" }).isDisabled());
await page.getByRole("group", { name: /dice lo mismo/ }).getByLabel("Sí").check();
await page.getByRole("group", { name: /aplica a los hechos/ }).getByLabel("Sí").check();
await page.getByRole("group", { name: /completa/ }).getByLabel("No").check();
await axe("an answer with its review form open");
await page.getByRole("button", { name: "Guardar calificación" }).click();
await page.getByText("Calificación guardada.").waitFor();
check("Review: saving says so and offers to change it", (await page.getByRole("button", { name: "Cambiar mi calificación" }).count()) === 1);
// ADR-081 (Brand.md 8.5): "Exportar PDF" fetches each answer's receipt and prints it after its dossier
await page.goto(`${BASE}/investigacion?c=${RESEARCH_ID}`);
await page.locator(".dossier").first().waitFor();
await page.evaluate(() => { window.__printed = 0; window.print = () => { window.__printed += 1; }; });
check("Export: the receipt is not on screen before exporting", (await page.locator(".receipt-print").count()) === 0);
await page.getByRole("button", { name: "Exportar PDF" }).click();
await page.waitForFunction(() => window.__printed === 1, null, { timeout: 10_000 }).catch(() => {});
await page.emulateMedia({ media: "print" });
const printed = page.locator(".receipt-print");
check("Export: printing waits for the receipts, then prints once", (await page.evaluate(() => window.__printed)) === 1 && (await printed.count()) === 1);
const ptext = (await printed.isVisible()) ? await printed.innerText() : "";
check("Export: the printed dossier ends with its receipt, including what code does not verify", ptext.includes("Constancia de verificación") && ptext.includes("1 de 1 citas existen en el corpus") && ptext.includes("Que la norma citada aplique a los hechos del caso."));
check("Export: the on-screen receipt button is not printed", !(await page.getByRole("button", { name: /¿Por qué confiar\?/ }).isVisible()));
await page.emulateMedia({ media: "screen" });
await page.goto(`${BASE}/argumentar?c=${CASE_ID}`);
await page.locator(".thread").waitFor();
check("Argumentar: the debate starts from the same argument box, with its rounds", (await page.getByRole("button", { name: "Debatir", exact: true }).count()) === 1 && (await page.getByLabel("Número de rondas", { exact: true }).count()) === 1);

// ---- comparison runs (ADR-061, Brand.md 9.11) ---------------------------------------------------
await page.goto(`${BASE}/comparar?run=${RUN_ID}`);
await page.locator("#compare-result").waitFor();
const cmp = await page.locator(".tool-page").innerText();
check("Comparar: a run in the link reopens with its question", cmp.includes("Pregunta: ¿Cuándo existe un contrato de arrendamiento?"));
check("Comparar: a cancelled run says so and why its pending column has no answer", cmp.includes("Comparación cancelada") && cmp.includes("No se ejecutó: la comparación se interrumpió."));
check("Comparar: the finished column keeps its verified answer", (await page.locator(".compare-column").first().innerText()).includes("Hay arrendamiento"));
check("Comparar: the recent list shows the run, marked as the open one", (await page.locator('.compare-recent li[aria-current="true"]').innerText()).includes("Cancelada"));
await page.locator(".compare-recent li").first().getByRole("button", { name: "Eliminar" }).click();
check("Comparar: deleting a run asks first", (await page.locator(".compare-recent li").first().innerText()).includes("¿Eliminar esta comparación?"));
await page.locator(".compare-recent li").first().getByRole("button", { name: "Conservar" }).click();

// ---- firm documents (ADR-025, Brand.md 9.7) ----------------------------------------------------
await page.goto(`${BASE}/documentos?matter=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b`);
await page.locator(".file-item").first().waitFor();
check("Documentos: the upload form says what is kept and who will see it", (await page.locator(".file-form").innerText()).includes("El archivo original no se guarda") && (await page.locator(".file-form").innerText()).includes("solo lo verán los miembros del asunto"));
check("Documentos: nothing can be sent without a file", await page.getByRole("button", { name: "Subir y procesar" }).isDisabled());
check("Documentos: the matter of the link is preselected", (await page.locator(".file-form").getByLabel("Asunto").inputValue()) === "0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b");
const fileRows = page.locator(".file-item");
check("Documentos: a ready file shows its citable parts and its matter", (await fileRows.nth(0).innerText()).includes("Listo · 7 partes citables") && (await fileRows.nth(0).innerText()).includes("Pérez vs. ACME"));
check("Documentos: a failed file says why in plain words and what to do", (await fileRows.nth(1).innerText()).includes("No se pudo procesar") && (await fileRows.nth(1).innerText()).includes("PDF escaneado"));
check("Documentos: only the uploader (or an admin) gets the delete button", (await fileRows.nth(0).getByRole("button", { name: "Eliminar" }).count()) === 1 && (await fileRows.nth(1).getByRole("button", { name: "Eliminar" }).count()) === 0);
await fileRows.nth(0).getByRole("button", { name: "Ver el texto extraído" }).click();
await page.locator(".file-units li").first().waitFor();
check("Documentos: the extracted text is shown part by part, as text", (await page.locator(".file-units li").count()) === 2 && (await page.locator(".file-unit-text").first().innerText()).startsWith("PRIMERA.- OBJETO"));
check("Documentos: 'Preguntar sobre este documento' opens a conversation in its matter", (await fileRows.nth(0).getByRole("link", { name: "Preguntar sobre este documento" }).getAttribute("href")) === "/conversar?matter=0b9d6f1e-2c3a-4e5f-8a9b-1c2d3e4f5a6b");
await fileRows.nth(0).getByRole("button", { name: "Eliminar" }).click();
check("Documentos: deleting asks first and says what is lost", (await fileRows.nth(0).innerText()).includes("¿Eliminar el documento? Se borra su texto"));
await fileRows.nth(0).getByRole("button", { name: "Cancelar" }).click();

// ---- login form behaviour (API is down on purpose) --------------------------------------------
await page.goto(`${BASE}/login`);
await page.getByLabel("Despacho").fill("despacho-demo");
await page.getByLabel("Correo electrónico").fill("abogada@despacho.mx");
await page.getByLabel("Contraseña", { exact: true }).fill("secreto");
await page.getByRole("button", { name: "Entrar" }).click();
// Next injects its own empty role=alert route announcer: scope to the form message.
await page.locator(".form-status").waitFor();
check("API down shows an unavailable message, not a crash", (await page.locator(".form-status").innerText()).includes("no está disponible"));
check("the message is announced to assistive tech (role=alert)", (await page.locator(".form-status").getAttribute("role")) === "alert");
check("the submit button recovers after the error", await page.getByRole("button", { name: "Entrar" }).isEnabled());
check("the password is never put in the URL or the DOM text", !page.url().includes("secreto") && !(await page.content()).includes("secreto"));
await page.getByLabel("Mostrar contraseña").check();
check("'Mostrar contraseña' reveals what was typed", (await page.getByLabel("Contraseña", { exact: true }).getAttribute("type")) === "text");
check("the login says whom to ask for access", (await page.locator(".login-card").innerText()).includes("administradora de su despacho"));

// ---- protection ------------------------------------------------------------------------------
// ---- privacy notice of the testing period (ADR-119, Brand.md 9.17) ------------------------------
await page.route("**/api/v1/notice/acceptance", (route) => route.fulfill({ json: { version: "2026-12-10", accepted_at: null, required: true } }));
await page.goto(`${BASE}/conversar`);
await page.waitForURL("**/privacidad");
check("Privacidad: a visitor from the internet who has not accepted is taken to the notice", new URL(page.url()).pathname === "/privacidad");
await page.getByRole("heading", { level: 1, name: "Aviso de privacidad del periodo de prueba" }).waitFor();
const accept = page.getByRole("button", { name: "Aceptar y continuar" });
check("Privacidad: the notice says to use fictional cases and asks first", (await page.locator(".tool-page").innerText()).includes("Use solo casos ficticios") && (await page.locator(".reform-notice").count()) === 1 && (await accept.isDisabled()));
await page.getByLabel("Leí este aviso y usaré solo casos ficticios durante la prueba.").check();
check("Privacidad: the checkbox enables the acceptance", await accept.isEnabled());
await axe("privacidad (light)");
await pick("Oscuro");
await axe("privacidad (dark)");
await pick("Claro");
await page.unroute("**/api/v1/notice/acceptance");
const anon = await browser.newContext();
const anonPage = await anon.newPage();
await anonPage.goto(`${BASE}/privacidad`);
check("without a session, the privacy notice is readable", new URL(anonPage.url()).pathname === "/privacidad" && (await anonPage.getByRole("heading", { level: 1 }).innerText()).includes("Aviso de privacidad"));
await anonPage.goto(`${BASE}/login`);
check("the sign-in card links to the privacy notice", (await anonPage.getByRole("link", { name: "Aviso de privacidad del periodo de prueba" }).count()) === 1);
await anonPage.goto(`${BASE}/`);
check("without a session, / redirects to /login", new URL(anonPage.url()).pathname === "/login");
await anon.close();

check("no request left localhost", external.length === 0, external.join(", "));
check("no CSP violation reported by the browser", cspErrors.length === 0, cspErrors.join(" | ").slice(0, 200));
const realErrors = consoleErrors.filter((e) => !/Failed to load resource.*(503|404)/.test(e));
check("no unexpected console errors", realErrors.length === 0, realErrors.join(" | ").slice(0, 300));

await browser.close();
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
