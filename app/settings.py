"""Typed settings (WS0.T06 subset: database access). No credentials live in code paths other than
these dev defaults, which match docker-compose.yml and `.env.example`."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    legalai_pg_host: str = "127.0.0.1"
    legalai_pg_port: int = 5432
    legalai_db_name: str = "legalai"

    postgres_password: str = "dev-superuser-only"
    legalai_migrator_password: str = "dev-migrator"
    legalai_app_password: str = "dev-app"
    legalai_ingestor_password: str = "dev-ingestor"
    legalai_provisioner_password: str = "dev-provisioner"

    # --- retrieval (rag.md defaults; tune only with eval evidence) ---------------------------
    retrieval_arm_top: int = 40
    retrieval_rrf_k: int = 60
    retrieval_rrf_top: int = 20
    # ADR-048: "rrf" (ranks only) or "convex" (alpha * semantic + (1 - alpha) * lexical, each arm's
    # scores min-max normalised per query). Stays "rrf" unless the measurements say otherwise.
    retrieval_fusion: Literal["rrf", "convex"] = "rrf"
    # rag.md "baselines before optimization": per-arm runs. "both" is the product; "semantic" or
    # "lexical" empties the other arm. Measurement switch only (eval runs), never a product option.
    retrieval_arms: Literal["both", "semantic", "lexical"] = "both"
    # False keeps the fused order (no rerank ordering); the tau gate still reads the rerank scores,
    # so the gate is the same and only the order of the context changes. Measurement switch only.
    retrieval_rerank_order: bool = True
    retrieval_convex_alpha: float = 0.5
    # ADR-037 (C): add the units the hits refer to ("en los términos del artículo 48") to the
    # context, after everything else. Off until the golden suite says otherwise.
    retrieval_crossref: bool = False
    retrieval_crossref_max: int = 3  # referenced stems (articles or fracciones) per query
    retrieval_crossref_max_units: int = 6  # units loaded for them
    # ADR-042 (D), 2026-11-28: 5 instead of 8. Same golden outcome on every case, regenerations
    # 0.16 -> 0.04, p90 answer 71.9 s -> 49.2 s, char precision 0.133 -> 0.201 (recall 0.89 -> 0.85)
    retrieval_rerank_top: int = 5
    retrieval_context_budget_tokens: int = 12_000
    # tau is CALIBRATED from probe sets (ADR-007), never guessed: None = the gate refuses to run.
    refusal_tau: float | None = None
    refusal_min_fragments: int = 1  # ADR-007(c): evaluate >= m fragments above tau
    # ADR-033: workflows that answer as typed records (JSON schema) instead of free text, adopted
    # for Dossier Builder on 2026-11-28 after 3 golden runs per arm. Only used with a model client
    # that has `supports_schema` (Ollama); the Claude profile keeps free text. Set () to turn off.
    typed_records_workflows: tuple[str, ...] = ("dossier_builder",)

    # --- local model stack (ADR-014): every model runs on this machine through Ollama -------
    ollama_url: str = "http://localhost:11434"
    embedder_model: str = "bge-m3"
    embedder_window: int = 8192  # bge-m3 context length, read from the runtime (/api/show)
    llm_num_ctx: int = (
        20_480  # per-call context for the chat model (context budget + answer + prompt)
    )
    llm_timeout_s: float = 600.0
    # --- model profiles (ADR-024): chosen per conversation, fixed at creation ------------------
    model_profile_default: Literal["gemma", "qwen", "claude"] = "gemma"
    # Remote profile: usable only with a key here (from .env, never the repo) AND the firm's
    # explicit opt-in (tenant_model_policy). Without the key the profile is listed as unavailable.
    anthropic_api_key: SecretStr | None = None
    anthropic_effort: Literal["low", "medium", "high"] = "medium"
    # Claude Opus 5.5 always thinks and thinking counts toward max_tokens: the answer cap of the
    # alias is raised by this headroom so reasoning cannot eat the answer.
    anthropic_thinking_headroom_tokens: int = 8_000
    anthropic_timeout_s: float = 300.0
    # --- chunking (rag.md); stored with every chunk, changing them = new generation (ADR-006) ---
    chunk_min_tokens: int = 80
    chunk_max_tokens: int = 800
    # --- demo auth -------------------------------------------------------------------------------
    jwt_secret: str = "dev-only-change-me-32-bytes-minimum!!"
    jwt_ttl_minutes: int = 480
    environment: str = "dev"  # anything else refuses the default JWT secret (see main.create_app)
    rate_tenant_per_s: float = 2.0
    rate_tenant_burst: int = 30
    rate_user_per_s: float = 0.5
    rate_user_burst: int = 10

    # --- conversations (ADR-016) -------------------------------------------------------------
    conversation_history_turns: int = 3  # previous exchanges the model sees, in the USER turn
    conversation_history_chars: int = 6_000  # clip of that history (newest kept)
    conversation_carry_max: int = 12  # ids cited earlier in the conversation, carried into context
    conversation_case_max_chars: int = 8_000  # facts + claim of a case

    # --- citation validator (rag.md) ---------------------------------------------------------
    validator_max_retries: int = 1  # one regeneration, then a system-written refusal
    validator_regen_max_tokens: int = 4096  # its own cap, never the model default
    # ADR-017: reform watcher (the only component that may reach the network) and its alerts
    reform_watch_timeout_s: float = 120.0
    reform_watch_user_agent: str = "LegalAI-ReformWatcher/1.0"
    reform_watch_max_bytes: int = 60 * 1024 * 1024
    reform_alert_days: int = 365  # a reform older than this no longer raises alerts
    # ADR-103: a new version in which this many articles (and this share of the shared ones) carry
    # another article's previous text is held, not ingested (every recorded reform: 0 or 1; the
    # shuffled California extraction of ADR-099: 648 of 2 636)
    reform_moved_max: int = 10
    reform_moved_max_share: float = 0.02
    # ADR-026: California's archive is read by byte ranges; the first run reads every section of
    # the code once (~2 700 requests for the Labor Code), later runs only the changed ones.
    leginfo_max_requests: int = 4_000
    # ADR-027: the legal news feed (fixed rules, no model)
    news_feed_size: int = 30  # per country (ADR-082): Mexico and the United States each
    news_recent_days: int = 30  # reforms and index changes older than this are not news
    news_half_life_days: float = 7.0  # recency bonus halves every week
    news_min_press_terms: float = 1.0  # legal-term weight a general outlet's item needs
    news_excerpt_chars: int = 280  # the source's own summary, clipped
    news_max_per_source: int = 10  # no single source fills the feed (official index, SCJN)
    # ADR-083: LAN mode (off unless `dev-up.ps1 -Lan` / `python -m app.lan serve` is started). Only
    # the gateway listens on the network; it forwards to the web server on loopback.
    # ADR-086: a matter's search returns at most this many hits (lexical, no model)
    matter_search_max_hits: int = 50
    # ADR-094: the page asks to review 1 stored answer in this many (the same answers for every
    # reviewer)
    review_sample_every: int = 5
    lan_port: int = 3180
    lan_web_url: str = "http://127.0.0.1:3100"  # the web server (`next start`), loopback only
    lan_pairing_minutes: int = 10  # a pairing link works once, for this long
    lan_device_days: int = 30  # a paired device pairs again after this
    lan_devices_path: str = ".run/lan_devices.json"  # SHA-256 digests only; git-ignored
    # ADR-117: remote mode, the same gateway bound to loopback behind Tailscale Funnel (HTTPS)
    remote_port: int = 3190  # loopback only; the tunnel connects here
    remote_host: str | None = None  # the tunnel's public name; None = asked from `tailscale status`
    remote_pairing_hours: int = 72  # a link sent to a lawyer elsewhere works once, for this long
    # ADR-118: failed sign-ins per (firm, email), counted before the password is checked
    login_max_failures: int = 5  # failures within the window that lock that pair
    login_window_seconds: int = 900
    login_lockout_seconds: int = 900  # how long a locked pair is refused, right password or not
    login_global_failures_per_minute: int = 30  # across every pair: a spray across accounts
    # ADR-119: the privacy notice of the testing period; a remote visitor accepts it first
    privacy_notice_version: str = "2026-12-10"  # a new text is a new version, accepted again
    privacy_operator: str | None = None  # who runs this installation, shown in the notice (.env)
    privacy_contact: str | None = None  # where a tester asks for access, correction or deletion
    # ADR-028: key-points sheet of a matter (its own cited sources only; one page)
    cheatsheet_conversations_max: int = 12  # newest conversations of the matter read
    cheatsheet_turns_per_conversation: int = 3  # last exchanges of each, in the USER turn
    cheatsheet_material_chars: int = 14_000  # clip of the whole material (matter first)
    cheatsheet_max_sources: int = 24  # most-cited units shown to the model
    # drop earlier answers' [cite: ...] markers from the material (measured, see PLAN 2026-11-17)
    cheatsheet_strip_material_cites: bool = True
    # Retrieval experiments (golden protocol, 2026-11-08). Off by default until measured:
    # lexical_match "any" ORs the query lexemes (websearch_to_tsquery ANDs them: a natural question
    # matched nothing); rerank_breadcrumb scores breadcrumb + text, as the chunks were embedded.
    lexical_match: Literal["all", "any"] = "all"
    # ADR-022: a unit the query names explicitly ("artículo 123, apartado B, fracción XIII de la
    # Constitución") is resolved by the citation grammar and placed first; it passes the tau gate.
    retrieval_explicit_reference: bool = True
    retrieval_explicit_max: int = (
        8  # units taken from explicit references (an article's fracciones)
    )
    rerank_breadcrumb: bool = True  # ADR-122: score what was embedded; tau calibrated on it
    # ADR-020: the units of an expanded article are citable (they are rendered to the model)
    context_citable_units: bool = True
    # ADR-023: a unit inside an apartado expands to that apartado, not to the whole article
    context_unit_apartado: bool = True
    # ADR-025: the firm's own documents (client files)
    client_file_max_bytes: int = 25 * 1024 * 1024
    client_file_max_chars: int = 3_000_000  # extracted text (about 1 000 pages)
    client_file_stale_minutes: int = 60  # a job "processing" for longer was interrupted
    client_file_min_articles: int = 3  # fewer articles than this: not a statute, generic grammar
    # OCR of scanned pages of a firm's PDF (ADR-030; values from Markdown-Conversor's ADR-017)
    ocr_languages: str = "spa+eng"
    ocr_dpi: int = 300  # Tesseract's recommended minimum for body text
    ocr_min_confidence: float = 0.6  # a page under this mean word confidence is left out
    ocr_max_pages: int = 200  # scanned pages per upload (~3-4 s each on CPU: ~12 minutes)
    ocr_tesseract_cmd: str | None = None  # default: PATH, then C:/Program Files/Tesseract-OCR
    ocr_tessdata: str | None = None  # default: %LOCALAPPDATA%/legalai or tomd/tessdata
    validator_quote_min_words: int = 5  # a quoted run shorter than this is not checked
    # ADR-075: a bracket of whole cite_ids written without `cite:` is a citation (replay-measured)
    validator_bare_cites: bool = True
    validator_coverage_min_words: int = 6  # shorter units (headings, labels) need no citation
    # ADR-055/057: pipelines of model steps. A comparison answers once per jurisdiction (~36 s each
    # with the local drafting model), so the count and the wall time are bounded; a pipeline that
    # reaches a bound stops with a system status, never a silent truncation.
    compare_max_jurisdictions: int = 4
    pipeline_max_seconds: int = 600
    # ADR-061: runs queue behind ONE background thread; a user may hold this many queued or running
    # at once (more is refused, not queued), and the list shows the newest `pipeline_runs_listed`.
    pipeline_max_active_per_user: int = 3
    pipeline_runs_listed: int = 20
    # ADR-056: a planner (the utility model, JSON schema) splits a multi-issue question into
    # sub-questions that only ADD searches: the user's own query keeps its ranks and alone decides
    # the tau gate; each sub-question may add its best hit(s) that clear tau. Off by default
    # (empty), switched on per workflow only with a golden run that says so.
    planner_workflows: tuple[str, ...] = ()
    # ADR-054 B: in MX state/municipal sessions, the state's own units that clear tau rank ahead of
    # the federal-matters-only codes (CCF, CPF). On since 2026-11-28 (measured, ADR-054 B).
    retrieval_local_first: bool = True
    planner_max_subqueries: int = 3
    planner_max_words: int = 25
    planner_hits_per_subquery: int = 1
    planner_max_tokens: int = 256
    # ADR-058: automatic sparring rounds (attack, then strengthen, per round). A strengthened
    # argument whose cited units equal the previous round's and whose text is at least this
    # similar (difflib ratio) ends the debate as a repetition.
    debate_max_rounds: int = 3
    debate_repeat_ratio: float = 0.9
    # ADR-059: the matter's description and the code-computed word diff travel in the USER turn of
    # an impact note, clipped to these sizes.
    impact_material_chars: int = 2000
    impact_diff_chars: int = 3000
    impact_max_units: int = 40  # units of one article read per version
    # ADR-070: label each fragment of an impact note as the previous or the current text (both
    # versions otherwise carry the same citation). Kept only if the measurement says so.
    impact_version_labels: bool = True
    impact_moved_min_words: int = 8  # a removed run this long that appears elsewhere = moved

    @model_validator(mode="after")
    def _retrieval_consistent(self) -> Self:
        if not 0 < self.retrieval_rerank_top <= self.retrieval_rrf_top <= self.retrieval_arm_top:
            raise ValueError("need 0 < rerank_top <= rrf_top <= arm_top")
        if self.retrieval_rrf_k < 1 or self.refusal_min_fragments < 1:
            raise ValueError("rrf_k and refusal_min_fragments must be >= 1")
        if not 0.0 <= self.retrieval_convex_alpha <= 1.0:
            raise ValueError("retrieval_convex_alpha must be within [0, 1]")
        if not (
            1 <= self.planner_max_subqueries <= 5
            and 1 <= self.planner_hits_per_subquery <= 3
            and 3 <= self.planner_max_words <= 60
            and 32 <= self.planner_max_tokens <= 512
        ):
            raise ValueError("planner bounds out of range (ADR-056)")
        if not (1 <= self.debate_max_rounds <= 5 and 0.5 <= self.debate_repeat_ratio <= 1.0):
            raise ValueError("need 1 <= debate_max_rounds <= 5 and 0.5 <= debate_repeat_ratio <= 1")
        if self.pipeline_max_active_per_user < 1 or not 1 <= self.pipeline_runs_listed <= 100:
            raise ValueError(
                "need pipeline_max_active_per_user >= 1 and 1 <= pipeline_runs_listed <= 100"
            )
        if not 1 <= self.review_sample_every <= 100:
            raise ValueError("need 1 <= review_sample_every <= 100 (ADR-094)")
        if not 2 <= self.compare_max_jurisdictions <= 8 or self.pipeline_max_seconds < 30:
            raise ValueError(
                "need 2 <= compare_max_jurisdictions <= 8 and pipeline_max_seconds >= 30"
            )
        return self

    def url(self, user: str, password: str, database: str | None = None) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=self.legalai_pg_host,
            port=self.legalai_pg_port,
            database=database or self.legalai_db_name,
        )

    def superuser_url(self, database: str | None = None) -> URL:
        return self.url("postgres", self.postgres_password, database)

    def migrator_url(self, database: str | None = None) -> URL:
        return self.url("legalai_migrator", self.legalai_migrator_password, database)

    def app_url(self, database: str | None = None) -> URL:
        return self.url("legalai_app", self.legalai_app_password, database)

    def ingestor_url(self, database: str | None = None) -> URL:
        return self.url("corpus_ingestor", self.legalai_ingestor_password, database)

    def provisioner_url(self, database: str | None = None) -> URL:
        return self.url("legalai_provisioner", self.legalai_provisioner_password, database)


@lru_cache
def get_settings() -> Settings:
    return Settings()
