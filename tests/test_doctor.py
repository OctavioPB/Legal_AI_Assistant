"""The doctor must be green on a healthy database AND red when an invariant is sabotaged.
Sabotage happens inside a transaction that is rolled back, so nothing leaks into other tests."""

from __future__ import annotations

import uuid

from sqlalchemy import Connection, Engine, text

from app import doctor
from app.orchestration.aliases import AliasRegistry
from app.settings import Settings
from tests import helpers


def failed(checks: list[doctor.Check]) -> list[str]:
    return [c.name for c in checks if c.status == "FAIL"]


def test_healthy_database_has_no_failures(admin_engine: Engine) -> None:
    with admin_engine.connect() as conn:
        results = doctor.run_all(conn, Settings(), AliasRegistry())  # a blank, unpinned stack
        conn.rollback()
    assert failed(results) == []
    warns = {c.name for c in results if c.status == "WARN"}
    assert any("aliases" in w for w in warns) and any("tau" in w for w in warns)  # honest warnings


def test_the_doctor_checks_the_pins_and_tau_the_api_actually_loads() -> None:
    """Regression: it checked a blank registry and a tau-less Settings, so it warned "unpinned" and
    "tau is None" about a stack whose pins and calibration record were both in place."""
    from app.main import load_tau

    by_name = {c.name: c for c in doctor.check_repo(load_tau(Settings()))}
    assert by_name["LLM aliases pinned to verified model ids"].status == "PASS"
    assert by_name["refusal tau calibrated (ADR-007)"].status == "PASS"


def test_the_ocr_check_passes_with_tesseract_and_warns_without_it() -> None:
    """ADR-030: scanned uploads need Tesseract with spa+eng; without it they fail (WARN, not FAIL)."""
    ok = doctor.check_ocr(Settings())
    assert ok.status == "PASS", ok.detail
    gone = doctor.check_ocr(Settings(ocr_tesseract_cmd="Z:/no/tesseract.exe"))
    assert gone.status == "WARN"
    unknown = doctor.check_ocr(Settings(ocr_languages="spa+xyz"))
    assert unknown.status == "WARN" and "xyz" in unknown.detail


def sabotage(admin_engine: Engine, statement: str, check: object) -> list[str]:
    with admin_engine.connect() as conn:
        conn.execute(text(statement))
        names = failed(check(conn))  # type: ignore[operator]
        conn.rollback()
    return names


def test_unforced_rls_is_detected(admin_engine: Engine) -> None:
    names = sabotage(
        admin_engine, "ALTER TABLE chunks NO FORCE ROW LEVEL SECURITY", doctor.check_rls
    )
    assert names == ["RLS ENABLE+FORCE and policies on chunks"]


def test_disabled_rls_is_detected(admin_engine: Engine) -> None:
    names = sabotage(
        admin_engine, "ALTER TABLE dossiers DISABLE ROW LEVEL SECURITY", doctor.check_rls
    )
    assert names == ["RLS ENABLE+FORCE and policies on dossiers"]


def test_a_bypassrls_app_role_is_detected(admin_engine: Engine) -> None:
    names = sabotage(admin_engine, "ALTER ROLE legalai_app BYPASSRLS", doctor.check_roles)
    assert names == ["role legalai_app has no privileged attributes"]


def test_a_superuser_app_role_is_detected(admin_engine: Engine) -> None:
    names = sabotage(admin_engine, "ALTER ROLE corpus_ingestor SUPERUSER", doctor.check_roles)
    assert names == ["role corpus_ingestor has no privileged attributes"]


def test_ddl_privilege_for_the_app_role_is_detected(admin_engine: Engine) -> None:
    names = sabotage(
        admin_engine, "GRANT CREATE ON SCHEMA public TO legalai_app", doctor.check_roles
    )
    assert "legalai_app cannot CREATE in schema public" in names


def test_a_fail_open_policy_is_detected_by_behaviour(admin_engine: Engine) -> None:
    # a permissive extra policy makes `tenants` visible without any tenant context
    stmt = "CREATE POLICY leak ON tenants FOR SELECT TO legalai_app USING (true)"
    names = sabotage(admin_engine, stmt, doctor.check_behaviour)
    assert "fail-closed: no tenant context sees nothing (not even PUBLIC)" in names


def test_two_live_generations_are_detected(
    app_engine: Engine,
    ingestor_engine: Engine,
    admin_engine: Engine,
    tenant_a: uuid.UUID,
    tenant_b: uuid.UUID,
) -> None:
    helpers.seed_overlapping_tenants(app_engine, ingestor_engine, tenant_a, tenant_b)
    with admin_engine.connect() as conn:
        assert failed(doctor.check_generations(conn)) == []
        conn.execute(
            text("UPDATE chunks SET embedding_revision = 'r-other' WHERE cite_id LIKE '%ART47%'")
        )
        names = failed(doctor.check_generations(conn))
        conn.rollback()
    assert names == ["one embedding/chunker generation is live (invariant 5)"]


def test_a_broken_search_config_is_detected(admin_engine: Engine) -> None:
    with admin_engine.connect() as conn:
        conn.execute(
            text(
                "ALTER TEXT SEARCH CONFIGURATION legal_es DROP MAPPING FOR asciiword, word, hword, hword_part, asciihword, hword_asciipart"
            )
        )
        names = failed(doctor.check_search_config(conn))
        conn.rollback()
    assert any("legal_es" in n for n in names)


def test_the_cli_reports_and_sets_the_exit_code(capsys, migrated_db: str) -> None:  # type: ignore[no-untyped-def]
    # The migrated test database, never the configured one: in CI that one exists (docker initdb)
    # but is never migrated, so the doctor found no tables and the test failed only there.
    code = doctor.main(["--database", migrated_db])
    out = capsys.readouterr().out
    assert code == 0 and "passed" in out and "failed" in out


def unused(_: Connection) -> None:  # keeps the Connection import meaningful for type checkers
    return None


def test_the_reform_watcher_checks(admin_engine: Engine, ingestor_engine: Engine, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """ADR-017: never run / stale / blocked sources warn; tau older than the last reform warns."""
    from tests.lawtext import ingest_law, v1, v2

    def by_name(conn: Connection) -> dict[str, doctor.Check]:
        return {c.name: c for c in doctor.check_reforms(conn, tmp_path / "tau.yaml")}

    with admin_engine.connect() as conn:
        assert by_name(conn)["reform watcher has run (ADR-017)"].status == "WARN"
    ingest_law(ingestor_engine, v1())
    ingest_law(ingestor_engine, v2(), "2026.10.01")
    with admin_engine.begin() as conn:
        pub = "00000000-0000-0000-0000-000000000001"
        conn.execute(text(
            "INSERT INTO source_checks (tenant_id, official_id, source, outcome) VALUES "
            f"('{pub}', 'LFT', 'https://x', 'blocked'), ('{pub}', 'CPF', 'https://y', 'unchanged')"
        ))  # fmt: skip
        ids = conn.execute(text("SELECT id FROM documents ORDER BY ingested_at")).scalars().all()
        conn.execute(text(
            "INSERT INTO corpus_changes (tenant_id, official_id, old_document_id, new_document_id, "
            f"source_uri, counts) VALUES ('{pub}', 'LFT', :a, :b, 'x', '{{}}')"
        ), {"a": ids[0], "b": ids[1]})  # fmt: skip
    (tmp_path / "tau.yaml").write_text("tau: 0.5\ncalibrated_on: '20200101'\n", encoding="utf-8")
    with admin_engine.connect() as conn:
        got = by_name(conn)
    assert got["reform watcher has run (ADR-017)"].status == "PASS"
    assert got["official sources reachable by the watcher"].status == "WARN"
    assert "LFT" in got["official sources reachable by the watcher"].detail
    assert got["tau calibrated after the last reform (ADR-007/017)"].status == "WARN"
    (tmp_path / "tau.yaml").write_text("tau: 0.5\ncalibrated_on: '29991231'\n", encoding="utf-8")
    with admin_engine.connect() as conn:
        assert by_name(conn)["tau calibrated after the last reform (ADR-007/017)"].status == "PASS"


def test_the_residency_check_reads_the_variable_ollama_starts_with() -> None:
    """ADR-041: one model at a time cost ~25 s per answer (measured); the check warns until it is >= 2."""
    assert doctor.check_model_residency({}).status == "WARN"
    assert doctor.check_model_residency({"OLLAMA_MAX_LOADED_MODELS": "1"}).status == "WARN"
    assert doctor.check_model_residency({"OLLAMA_MAX_LOADED_MODELS": "x"}).status == "WARN"
    ok = doctor.check_model_residency({"OLLAMA_MAX_LOADED_MODELS": "3"})
    assert ok.status == "PASS" and ok.detail == "OLLAMA_MAX_LOADED_MODELS=3"


def test_a_dated_repeal_that_took_effect_is_reported(
    admin_engine: Engine, ingestor_engine: Engine
) -> None:
    """ADR-105: a Texas section repealed from a future date stays in force until a parse after
    that date; the doctor says when the date has passed and the live index still shows it."""
    from datetime import date

    from app.db.session import PUBLIC_CORPUS_TENANT_ID, tenant_transaction
    from app.ingestion.model import DocMeta
    from app.ingestion.store import ingest_document
    from app.ingestion.tokens import ApproxCounter
    from tests.fakes import FakeEmbedder

    raw = (
        "§ 5.02. DEFINITIONS. In this chapter, family violence has the meaning assigned by the "
        "Family Code.\nRepealed by Acts 2025, 89th Leg., R.S., Ch. 202, Sec. 3.01, eff. April 1, "
        "2099.\n§ 5.03. NOTICE. A peace officer shall give notice to the victim."
    )
    meta = DocMeta(country="US", scope="TX", code="CCP", title="Tex. Code Crim. Proc.",
                   version_label="2026.12", language="en")  # fmt: skip
    with tenant_transaction(ingestor_engine, PUBLIC_CORPUS_TENANT_ID, allow_public=True) as c:
        jid = helpers.jurisdiction_id(c, "US", "state", "TX")
    ingest_document(
        ingestor_engine, PUBLIC_CORPUS_TENANT_ID, meta=meta, doc_type="statute",
        jurisdiction_id=jid, source_uri="file://tx-ccp.txt", raw_text=raw,
        embedder=FakeEmbedder(), counter=ApproxCounter(), official_id="TX_CRIMPROC", grammar="us",
    )  # fmt: skip
    with admin_engine.connect() as conn:
        [now] = doctor.check_dated_repeals(conn, today=date(2026, 12, 8))
        [later] = doctor.check_dated_repeals(conn, today=date(2099, 4, 1))
    assert now.status == "PASS"
    assert later.status == "WARN" and "TX_CRIMPROC 1" in later.detail


def test_freshness_checks_warn_on_a_detected_or_failing_source(
    admin_engine: Engine, ingestor_engine: Engine
) -> None:
    """ADR-111/114: the doctor reports a followed law whose source fails or lists a different
    file; a law that is not loaded says nothing."""
    from tests.lawtext import ingest_law, v1

    pub = "00000000-0000-0000-0000-000000000001"

    def by_name() -> dict[str, doctor.Check]:
        with admin_engine.connect() as conn:
            return {c.name: c for c in doctor.check_freshness(conn)}

    assert {c.status for c in by_name().values()} == {"PASS"}  # nothing loaded
    ingest_law(ingestor_engine, v1())  # official id LFT, a followed law of the registry
    got = by_name()
    assert got["every followed law has been visited by the watcher (ADR-111)"].status == "WARN"
    assert "LFT" in got["every followed law has been visited by the watcher (ADR-111)"].detail
    for outcome, name in (
        ("blocked", "no followed law's source is failing (ADR-111)"),
        ("detected", "no law lists a different file than the one held (ADR-114)"),
    ):
        with admin_engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO source_checks (tenant_id, official_id, source, outcome) "
                f"VALUES ('{pub}', 'LFT', 'https://x', '{outcome}')"
            ))  # fmt: skip
        assert by_name()[name].status == "WARN"
