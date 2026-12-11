"""Loads a demo firm of Morelia, Michoacán, by USING the app as a lawyer would (fictional data only).

Everything goes through the running API (127.0.0.1:8000) with the firm's own accounts, so every answer,
refusal, citation and verification shown in the demo was produced by the real pipeline and the local
models, not written by hand. Takes about half an hour (each answer is a real model call).

    uv run python scripts/demo/seed_michoacan.py            # needs the API, Postgres and Ollama up
    uv run python scripts/demo/seed_michoacan.py --reset    # first erases the demo firm (and only it)

The accounts are written to `.demo-michoacan-credentials` (git-ignored). The walkthrough to show a lawyer
is docs/operations/DEMO-MICHOACAN.md.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "demo"))
from documents import ESCRITO_DEMANDA, OUT, write_all  # noqa: E402

API = "http://127.0.0.1:8000"
BASE_SLUG = "villasenor-morelia"
SLUG = BASE_SLUG  # the slug in use (a rebuild takes the next free one)
FIRM = "Villaseñor & Asociados, Abogados (Morelia) — DEMO"
ADMIN = ("mariana.villasenor@villasenor-abogados.demo", "Lic. Mariana Villaseñor Ortiz")
ASSOCIATE = ("jorge.tapia@villasenor-abogados.demo", "Lic. Jorge Tapia Ruiz")
CREDS = ROOT / ".demo-michoacan-credentials"

LOG: list[str] = []


def say(msg: str) -> None:
    line = time.strftime("%H:%M:%S ") + msg
    LOG.append(line)
    print(line, flush=True)


def accounts(*args: str) -> str:
    r = subprocess.run(
        ["uv", "run", "python", "-m", "app.accounts", *args],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )  # fmt: skip
    if r.returncode:
        raise SystemExit(f"app.accounts {args[0]} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def password_of(out: str) -> str:
    m = re.search(r"^password:\s*(\S+)", out, re.M)
    assert m, "no password printed"
    return m.group(1)


class Lawyer:
    def __init__(self, email: str, password: str) -> None:
        self.c = httpx.Client(base_url=API, timeout=httpx.Timeout(900, connect=10))
        r = self.c.post("/auth/login", json={"tenant": SLUG, "email": email, "password": password})
        r.raise_for_status()
        self.c.headers["authorization"] = "Bearer " + r.json()["access_token"]
        self.c.headers["x-legalai-origin"] = "pc"

    def get(self, route: str, **params: Any) -> Any:
        for attempt in range(
            5
        ):  # a read is safe to repeat; Windows drops a local socket now and then
            try:
                r = self.c.get(route, params=params or None)
                break
            except httpx.TransportError:
                if attempt == 4:
                    raise
                time.sleep(3)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, body: Any = None, **kw: Any) -> Any:
        r = self.c.post(path, json=body, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"POST {path} -> {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None

    def stream(self, path: str, body: Any) -> dict[str, Any]:
        result: dict[str, Any] = {}
        with self.c.stream("POST", path, json=body) as s:
            if s.status_code >= 400:
                raise RuntimeError(f"POST {path} -> {s.status_code} {s.read()[:300]!r}")
            event = None
            for line in s.iter_lines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:") and event in ("result", "error"):
                    result = {"event": event, **json.loads(line[5:])}
        return result

    # ---- the lawyer's actions ---------------------------------------------------------------------
    def matter(
        self, title: str, client_ref: str, description: str, regime: str | None = None
    ) -> str:
        m = self.post("/matters", {"title": title, "client_ref": client_ref, "description": description,
                                    "labor_regime": regime})  # fmt: skip
        say(f"asunto: {title}")
        return str(m["id"])

    def conversation(self, kind: str, title: str, jur: int, persona: str, matter: str | None = None,
                     case: dict[str, str] | None = None) -> str:  # fmt: skip
        body: dict[str, Any] = {"kind": kind, "title": title, "jurisdiction_id": jur, "persona": persona,
                                "matter_id": matter}  # fmt: skip
        if case:
            body["case"] = case
        return str(self.post("/conversations", body)["id"])

    def ask(self, conv: str, text: str, action: str = "ask") -> dict[str, Any]:
        t0 = time.time()
        out = self.stream(
            f"/conversations/{conv}/messages/stream", {"text": text, "action": action}
        )
        res = out.get("result", {})
        status = res.get("status") or out.get("code") or "?"
        reason = res.get("refusal_reason") or ""
        say(f"  [{action}] {status} {reason} · {len(res.get('citations', []))} citas · "
            f"{time.time() - t0:.0f}s · {text[:70]}")  # fmt: skip
        return res

    def upload(self, path: Path, title: str, kind: str, jur: int, matter: str) -> str:
        r = self.c.post(
            "/files", params={"title": title, "kind": kind, "language": "es", "jurisdiction_id": jur,
                              "matter_id": matter},
            content=path.read_bytes(), headers={"content-type": "application/octet-stream"},
        )  # fmt: skip
        if r.status_code >= 400:
            raise RuntimeError(f"upload {path.name} -> {r.status_code} {r.text[:300]}")
        fid = str(r.json()["id"])
        for _ in range(180):
            st = self.get(f"/files/{fid}")
            if st.get("status") in ("ready", "failed", "interrupted"):
                break
            time.sleep(2)
        say(f"  documento: {title} -> {st.get('status')} {st.get('error_key') or ''}")
        return fid

    def units(self, fid: str) -> list[dict[str, str]]:
        data = self.get(f"/files/{fid}/text")
        return data if isinstance(data, list) else data.get("units", [])

    def unit_with(self, fid: str, words: str) -> str:
        for u in self.units(fid):
            if words.lower() in u["text"].lower():
                return u["cite_id"]
        raise RuntimeError(f"no unit with {words!r} in {fid}")

    def law_unit(self, law: str, article: str, contains: str | None = None) -> str:
        path = self.get(f"/laws/{law}/find", ref=article)["path"]
        node = self.get(f"/laws/{law}/node", path=path)
        cites = _cites(node)
        for c in cites:
            if contains is None or contains.lower() in c.get("text", "").lower():
                return str(c["cite_id"])
        raise RuntimeError(f"{law} art. {article}: no unit with {contains!r}")


def _cites(node: Any) -> list[dict[str, Any]]:
    """The list of citable units in a law node, whatever the key it travels under."""
    if isinstance(node, dict):
        for v in node.values():
            if isinstance(v, list) and v and isinstance(v[0], dict) and "cite_id" in v[0]:
                return v
    raise RuntimeError("no citable units in the node")


def jurisdiction(lw: Lawyer, state: str | None) -> int:
    for j in lw.get("/catalog/jurisdictions"):
        same = j["country"] == "MX" and j["state_code"] == state and not j["municipality"]
        level = "federal" if state is None else "state"
        if same and j["level"] == level:
            return int(j["id"])
    raise RuntimeError(f"no jurisdiction {state}")


def create_firm(reset: bool) -> tuple[str, str]:
    """An erased firm keeps its row as a tombstone (ADR-013), so its slug is never reused: a rebuild
    erases the active demo firm and takes the next free slug (villasenor-morelia, -2, -3, ...)."""
    global SLUG
    rows = {
        line.split()[0]: line.split()[1] for line in accounts("list").splitlines() if line.strip()
    }
    mine = [s for s in rows if s == BASE_SLUG or s.startswith(BASE_SLUG + "-")]
    active = [s for s in mine if rows[s] == "active"]
    if active and not reset:
        raise SystemExit(
            f"the demo firm {active[0]} already exists: run with --reset to rebuild it"
        )
    for old in active:
        say(f"borrando el despacho demo anterior {old} (solo ese)")
        accounts("offboard", "--slug", old, "--confirm", old, "--erase-audit")
    n = 1
    while (BASE_SLUG if n == 1 else f"{BASE_SLUG}-{n}") in rows:
        n += 1
    SLUG = BASE_SLUG if n == 1 else f"{BASE_SLUG}-{n}"
    admin = password_of(accounts("create-firm", "--slug", SLUG, "--name", FIRM, "--plan", "despacho",
                                 "--admin-email", ADMIN[0], "--admin-name", ADMIN[1]))  # fmt: skip
    assoc = password_of(
        accounts("add-user", "--slug", SLUG, "--email", ASSOCIATE[0], "--name", ASSOCIATE[1])
    )
    CREDS.write_text(
        f"firm:     {SLUG}\n\n{ADMIN[1]} (administradora)\nemail:    {ADMIN[0]}\npassword: {admin}\n\n"
        f"{ASSOCIATE[1]} (asociado)\nemail:    {ASSOCIATE[0]}\npassword: {assoc}\n",
        encoding="utf-8",
    )
    say(f"despacho creado: {SLUG} (cuentas en {CREDS.name})")
    return admin, assoc


FAMILY_REF = "FAM-2026-022"


def family(mv: Lawyer, mich: int, jorge: dict[str, Any]) -> str:
    """A child-support matter in Morelia: arrears, the automatic yearly increase, a higher pension."""
    fam = mv.matter(
        "Ramírez Soto vs. Morales Díaz — pensión alimenticia",
        FAMILY_REF,
        "Divorcio voluntario de 2023 (Juzgado Segundo Familiar de Morelia, exp. 412/2023). El convenio fijó $4,800.00 "
        "mensuales para Sofía (9 años) y Emiliano (6 años). El padre pagó hasta mayo de 2026 y nunca aplicó el "
        "incremento anual; desde enero de 2026 es gerente regional con $31,500.00 de sueldo. Representamos a la "
        "madre: pensiones vencidas, incremento, aumento de la pensión y descuento por nómina; valorar la denuncia por "
        "incumplimiento de la obligación alimentaria.",
    )
    mv.post(f"/matters/{fam}/members", {"user_id": jorge["user_id"]})
    convenio = mv.upload(OUT / "convenio-divorcio-ramirez-morales.docx",
                         "Convenio de divorcio Ramírez Soto / Morales Díaz (2023)", "convenio", mich, fam)  # fmt: skip
    recibo = mv.upload(OUT / "recibo-nomina-morales-diaz.docx", "Recibo de nómina del deudor, noviembre 2026",
                       "recibo_nomina", mich, fam)  # fmt: skip

    c = mv.conversation(
        "chat", "Alimentos: qué comprenden y cómo se actualizan", mich, "general", fam
    )
    mv.ask(c, "¿Qué comprenden los alimentos según el Código Familiar de Michoacán?")
    mv.ask(
        c,
        "¿La pensión alimenticia fijada en un convenio en cantidad determinada aumenta cada año según el Código "
        "Familiar de Michoacán?",
    )
    mv.ask(
        c,
        "¿Qué medidas toma el juez de instrucción en el auto de admisión de una demanda de alimentos en Michoacán?",
    )
    mv.ask(
        c,
        "¿Qué pensión alimenticia pactaron Claudia Ramírez Soto y Héctor Morales Díaz en su convenio de divorcio?",
    )

    r = mv.conversation("research", "Aumento de pensión y pensiones vencidas", mich, "general", fam)
    mv.ask(
        r,
        "¿Cómo se promueve el aumento de una pensión alimenticia en Michoacán y qué debe acreditarse para "
        "decretar alimentos?",
        "research",
    )
    mv.ask(
        r,
        "¿Qué pena establece el Código Penal para el Estado de Michoacán a quien incumpla su "
        "obligación de dar alimentos?",
        "research",
    )

    facts = {
        "side": "actor",
        "facts": "Por convenio aprobado en 2023 el padre paga $4,800.00 mensuales a sus dos hijos, de 9 y 6 años, "
        "que viven con la madre en Morelia. Desde enero de 2026 gana $31,500.00 mensuales. Dejó de pagar desde "
        "junio de 2026 y nunca actualizó la pensión.",
        "claim": "Pago de las pensiones vencidas con su incremento anual y aumento de la pensión.",
    }
    # One case per point: a single argument mixing both, or a second round in the same case, was refused
    # (validator coverage / model declined) when this was built; each point alone is answered. The model is
    # not deterministic across runs (ADR-070): a rebuild may still see a refusal; re-run that case.
    for title, argument in (
        (
            "Incremento automático no pagado",
            "La pensión fijada en el convenio en cantidad determinada debió incrementarse cada año de forma "
            "automática conforme al Código Familiar de Michoacán, por lo que el padre adeuda las pensiones "
            "vencidas con ese incremento.",
        ),
        (
            "Aumento proporcional de la pensión",
            "Los alimentos deben ser proporcionales a la posibilidad del que los da y a la necesidad de quien los "
            "recibe; como los ingresos del padre aumentaron, procede aumentar la pensión de los menores.",
        ),
    ):
        case = mv.conversation("case", title, mich, "general", fam, facts)
        mv.ask(case, argument, "attack")
        mv.ask(case, argument, "strengthen")

    for law, art, contains, note in (
        ("CFAM_MICH", "443", None, "Qué comprenden los alimentos: incluye educación de los hijos."),
        ("CFAM_MICH", "444", "proporcional", "Proporcionalidad: posibilidad del deudor y necesidad de los hijos."),
        ("CFAM_MICH", "451", None, "Incremento automático anual de la pensión fijada en cantidad determinada."),
        ("CFAM_MICH", "452", None, "Los menores gozan de la presunción de necesitar alimentos."),
        ("CFAM_MICH", "464", None, "Pensión provisional y descuento por nómina desde el auto de admisión."),
        ("CFAM_MICH", "474", None, "El aumento se promueve en juicio especial oral."),
        ("CP_MICH", "181", None, "Incumplimiento de la obligación alimentaria: valorar la denuncia."),
    ):  # fmt: skip
        mv.post(
            f"/matters/{fam}/sources", {"cite_id": mv.law_unit(law, art, contains), "note": note}
        )
    say("  fuentes guardadas: CFAM 443, 444, 451, 452, 464, 474; CP 181")
    for doc, words, law, art, contains, note in (
        (convenio, "TERCERA", "CFAM_MICH", "451", None,
         "El convenio fija una cantidad determinada y no prevé su actualización: la ley la da cada año."),
        (convenio, "CUARTA", "CFAM_MICH", "443", None,
         "Los gastos escolares y médicos forman parte de los alimentos, no son un favor del padre."),
        (recibo, "sueldo mensual", "CFAM_MICH", "444", "proporcional",
         "Ingreso actual del deudor: $31,500.00 más bono. Base para pedir el aumento proporcional."),
    ):  # fmt: skip
        mv.post(f"/matters/{fam}/links", {"document_cite_id": mv.unit_with(doc, words),
                                          "law_cite_id": mv.law_unit(law, art, contains), "note": note})  # fmt: skip
    say("  vínculos documento-ley: 3")
    for body in (
        "Adeudo al 30 de noviembre: seis mensualidades (junio a noviembre de 2026), $28,800.00 sin el incremento "
        "anual. Calcular el incremento con el INPC de 2024 y 2025.",
        "El recibo de nómina lo exhibió el propio deudor en la audiencia de convivencia del 21 de octubre; pedir al "
        "juez que oficie a la empresa para confirmar el ingreso.",
        "La clienta tiene los comprobantes de colegiatura de Sofía (Colegio Valladolid) y las recetas del pediatra "
        "de Emiliano: escanearlos para la demanda.",
    ):
        mv.post(f"/matters/{fam}/notes", {"body": body})
    say("  notas: 3")
    sheet = mv.stream(f"/matters/{fam}/cheatsheets/stream", {"language": "es"})
    say(f"  hoja de puntos clave (familiar): {sheet.get('event')} {str(sheet)[:120]}")
    return fam


def add_family() -> int:
    """Add only the family matter to the demo firm already built (no rebuild)."""
    global SLUG
    text = CREDS.read_text(encoding="utf-8")
    SLUG = re.search(r"firm:\s+(\S+)", text).group(1)  # type: ignore[union-attr]
    pw = re.search(re.escape(ADMIN[0]) + r"\npassword: (\S+)", text).group(1)  # type: ignore[union-attr]
    mv = Lawyer(ADMIN[0], pw)
    if any(m.get("client_ref") == FAMILY_REF for m in mv.get("/matters")):
        raise SystemExit(f"{SLUG} already has the matter {FAMILY_REF}")
    jorge = next(u for u in mv.get("/matters/colleagues") if u["email"] == ASSOCIATE[0])
    family(mv, jurisdiction(mv, "MICH"), jorge)
    (ROOT / ".run").mkdir(exist_ok=True)
    with (ROOT / ".run" / "demo-michoacan.log").open("a", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reset", action="store_true")
    ap.add_argument(
        "--add-family", action="store_true", help="add only the family matter to the built firm"
    )
    args = ap.parse_args()
    httpx.get(f"{API}/health", timeout=5).raise_for_status()
    write_all()
    if args.add_family:
        return add_family()
    admin_pw, _ = create_firm(args.reset)
    mv = Lawyer(ADMIN[0], admin_pw)
    MICH, FED = jurisdiction(mv, "MICH"), jurisdiction(mv, None)
    JAL, GTO = jurisdiction(mv, "JAL"), jurisdiction(mv, "GTO")
    jorge = next(u for u in mv.get("/matters/colleagues") if u["email"] == ASSOCIATE[0])
    ordinary = mv.get("/matters/regimes")[0]["code"]

    # ── 1. Labour: a packing-house supervisor in Uruapan, dismissed with a defective notice ──────────
    lab = mv.matter(
        "Pérez Gómez vs. Empacadora Aguacates del Balsas — despido injustificado",
        "LAB-2026-014",
        "Supervisora de línea de empaque en Uruapan desde el 3 de febrero de 2020 (salario diario $320.00). "
        "Despedida el 14 de noviembre de 2026 con un aviso que solo dice «pérdida de confianza», sin hechos ni "
        "fechas, entregado por el guardia el 18 de noviembre. Pretensión: indemnización constitucional, salarios "
        "caídos y prestaciones proporcionales; valorar reinstalación.",
        ordinary,
    )
    mv.post(f"/matters/{lab}/members", {"user_id": jorge["user_id"]})
    contrato = mv.upload(OUT / "contrato-trabajo-perez-gomez.docx", "Contrato individual de trabajo (Pérez Gómez)",
                         "contrato", MICH, lab)  # fmt: skip
    aviso = mv.upload(OUT / "aviso-rescision-perez-gomez.docx", "Aviso de terminación del 14-nov-2026",
                      "carta_despido", MICH, lab)  # fmt: skip
    mv.upload(OUT / "recibo-nomina-perez-gomez.docx", "Recibo de nómina 2a quincena oct-2026", "recibo_nomina",
              MICH, lab)  # fmt: skip

    c1 = mv.conversation("chat", "Requisitos del aviso de rescisión", MICH, "labor", lab)
    mv.ask(
        c1,
        "¿Qué requisitos debe cumplir el aviso de rescisión que el patrón entrega al trabajador cuando lo despide?",
    )
    mv.ask(
        c1,
        "¿Qué consecuencia tiene que el aviso de rescisión no refiera la conducta ni la fecha de los hechos que motivan el despido?",
    )
    mv.ask(c1, "Antes de demandar, ¿la trabajadora tiene que acudir al Centro de Conciliación?")
    mv.ask(
        c1,
        "¿Qué dice el aviso de terminación de la relación laboral que Empacadora Aguacates del Balsas entregó a Rosa Elena Pérez Gómez?",
    )

    r1 = mv.conversation("research", "Prescripción y prestaciones por despido", MICH, "labor", lab)
    mv.ask(
        r1,
        "¿En qué plazo prescribe la acción de la trabajadora despedida y desde cuándo empieza a contar?",
        "research",
    )
    mv.ask(
        r1,
        "¿Qué prestaciones puede reclamar la trabajadora despedida injustificadamente además de la indemnización de tres meses?",
        "research",
    )

    case = mv.conversation("case", "Demanda Pérez Gómez: aviso de rescisión defectuoso", MICH, "labor", lab, {
        "side": "actor",
        "facts": "La trabajadora ingresó el 3 de febrero de 2020 como supervisora de línea de empaque en una "
                 "empacadora de aguacate de Uruapan, con salario diario de $320.00. El 14 de noviembre de 2026 la "
                 "empresa fechó un escrito que da por terminada la relación «por pérdida de confianza y por faltas a "
                 "sus obligaciones», sin narrar conducta ni fecha. El guardia se lo entregó el 18 de noviembre; ella "
                 "no firmó de recibido. La empresa no lo comunicó al Tribunal.",
        "claim": "Indemnización constitucional de tres meses, salarios caídos, vacaciones, prima vacacional y "
                 "aguinaldo proporcionales.",
    })  # fmt: skip
    argument = ("El despido es injustificado: el aviso de rescisión no refiere ninguna conducta ni la fecha en que "
                "se cometió, y la empresa no lo comunicó al Tribunal, por lo que se presume la separación no "
                "justificada y procede la indemnización de tres meses de salario.")  # fmt: skip
    mv.ask(case, argument, "attack")
    mv.ask(case, argument, "strengthen")

    for law, art, contains, note in (
        ("LFT", "47", "aviso escrito", "Requisitos del aviso: conducta y fecha. El aviso de la empresa no los cumple."),
        ("LFT", "48", None, "Reinstalación o indemnización de tres meses; salarios caídos hasta 12 meses."),
        ("LFT", "518", None, "Dos meses desde el día siguiente a la separación; se suspende con la solicitud de conciliación."),
        ("LFT", "684-B", None, "Conciliación prejudicial obligatoria antes de demandar."),
    ):  # fmt: skip
        mv.post(
            f"/matters/{lab}/sources", {"cite_id": mv.law_unit(law, art, contains), "note": note}
        )
    say("  fuentes guardadas: LFT 47, 48, 518, 684-B")
    for doc, words, law, art, contains, note in (
        (aviso, "pérdida de confianza", "LFT", "47", "aviso escrito",
         "El aviso solo dice «pérdida de confianza»: no refiere conducta ni fecha, como exige el art. 47."),
        (contrato, "SÉPTIMA", "LFT", "47", None,
         "La propia cláusula remite al art. 47 y promete el aviso escrito que la ley exige."),
        (contrato, "QUINTA", "LFT", "84", None, "Salario base para la indemnización: integrar prestaciones (art. 84)."),
    ):  # fmt: skip
        mv.post(f"/matters/{lab}/links", {"document_cite_id": mv.unit_with(doc, words),
                                          "law_cite_id": mv.law_unit(law, art, contains), "note": note})  # fmt: skip
    say("  vínculos documento-ley: 3")
    for body in (
        "Cita con la clienta el 9 de diciembre: traer los recibos de nómina de 2025 y 2026, el gafete y los mensajes "
        "de WhatsApp del jefe de turno.",
        "La solicitud de conciliación se presentó el 2 de diciembre ante el Centro de Conciliación Laboral de "
        "Michoacán (sede Uruapan): suspende la prescripción (art. 518). Audiencia: 16 de diciembre.",
        "Testigo posible: Martha Ruiz, empacadora del mismo turno, vio la entrega del aviso en la caseta.",
    ):
        mv.post(f"/matters/{lab}/notes", {"body": body})
    say("  notas: 3")
    v = mv.post(
        "/verify",
        {"title": "Borrador de demanda Pérez Gómez", "text": ESCRITO_DEMANDA, "matter_id": lab},
    )
    say(f"  escrito revisado: {v.get('summary')}")

    # ── 2. Civil: unpaid rent of a shop in Morelia's historic centre ───────────────────────────────
    civ = mv.matter(
        "Inmobiliaria Tarascos vs. Comercializadora Purépecha — rentas vencidas",
        "CIV-2026-031",
        "Local comercial 4 en Av. Madero Poniente 1450, Centro Histórico de Morelia. Renta $18,500.00 + IVA. La "
        "arrendataria no paga desde junio de 2026 (seis mensualidades). Representamos a la arrendadora: rescisión, "
        "pago de rentas, pena convencional y desocupación; hay fiador solidario.",
    )
    mv.post(f"/matters/{civ}/members", {"user_id": jorge["user_id"]})
    arr = mv.upload(OUT / "contrato-arrendamiento-local-madero.docx", "Contrato de arrendamiento local 4 Madero",
                    "contrato", MICH, civ)  # fmt: skip
    c2 = mv.conversation("chat", "Arrendamiento: obligaciones y rescisión", MICH, "general", civ)
    mv.ask(c2, "¿Qué obligaciones tiene el arrendatario según el Código Civil de Michoacán?")
    mv.ask(
        c2,
        "¿Puede el arrendador pedir la rescisión del contrato si el arrendatario deja de pagar la renta?",
    )
    mv.ask(
        c2,
        "¿Cuál es la renta mensual pactada en el contrato de arrendamiento del local comercial de Inmobiliaria Tarascos?",
    )
    r2 = mv.conversation("research", "Vía para demandar rescisión y rentas", MICH, "general", civ)
    mv.ask(
        r2,
        "¿Qué requisitos debe contener el escrito de demanda conforme al Código de Procedimientos Civiles para el Estado de Michoacán?",
        "research",
    )
    mv.post(f"/matters/{civ}/sources", {"cite_id": mv.law_unit("CC_MICH", "1559"),
                                         "note": "Definición del arrendamiento y plazo máximo."})  # fmt: skip
    mv.post(f"/matters/{civ}/links", {"document_cite_id": mv.unit_with(arr, "CUARTA"),
                                      "law_cite_id": mv.law_unit("CC_MICH", "1559"),
                                      "note": "Plazo de dos años, dentro del máximo legal."})  # fmt: skip
    mv.post(f"/matters/{civ}/notes", {"body": "Estado de cuenta al 30 de noviembre: 6 mensualidades vencidas "
                                               "($111,000.00 + IVA). Pedir al cliente los comprobantes de depósito."})  # fmt: skip

    # ── 3. Commercial: an unpaid promissory note of an agro-supplier in Zamora ──────────────────────
    mer = mv.matter(
        "Agroinsumos del Bajío vs. Huertas San Juan — cobro de pagaré",
        "MER-2026-007",
        "Pagaré por $245,000.00 suscrito en Zamora el 15-ene-2026, vencido el 30-jun-2026, con aval. Intereses "
        "moratorios del 3 % mensual. Representamos a la beneficiaria: juicio ejecutivo mercantil.",
    )
    mv.upload(OUT / "pagare-agroinsumos-huertas-san-juan.docx", "Pagaré Huertas San Juan $245,000",
              "titulo_credito", MICH, mer)  # fmt: skip
    c3 = mv.conversation("chat", "Pagaré: requisitos, prescripción y vía", MICH, "corporate", mer)
    mv.ask(
        c3,
        "¿Qué requisitos debe contener un pagaré según la Ley General de Títulos y Operaciones de Crédito?",
    )
    mv.ask(c3, "¿En qué plazo prescribe la acción cambiaria directa derivada de un pagaré?")
    mv.ask(
        c3, "¿Qué documentos traen aparejada ejecución para promover un juicio ejecutivo mercantil?"
    )

    # ── 4. Criminal defence: theft in Zamora ─────────────────────────────────────────────────────────
    pen = mv.matter(
        "Defensa de Luis Alberto Huerta — robo en Zamora",
        "PEN-2026-003",
        "Imputado por robo de una motobomba (valor aproximado $14,000.00) en una huerta de Zamora. Primodelincuente; "
        "la víctima aceptaría la reparación del daño. Explorar acuerdo reparatorio.",
    )
    c4 = mv.conversation("chat", "Robo: pena y acuerdo reparatorio", MICH, "criminal", pen)
    mv.ask(
        c4,
        "¿Cómo sanciona el Código Penal de Michoacán el delito de robo según el valor de lo robado?",
    )
    mv.ask(
        c4,
        "¿En qué delitos procede un acuerdo reparatorio conforme al Código Nacional de Procedimientos Penales?",
    )

    # ── 4b. Family: child support in Morelia (Código Familiar, ADR-120) ──────────────────────────────
    family(mv, MICH, jorge)

    # ── 5. Outside any matter: quick questions, an honest refusal, a comparison of three states ────
    c5 = mv.conversation("chat", "Consultas rápidas", MICH, "labor")
    mv.ask(
        c5, "¿Cuántos días de vacaciones le corresponden a un trabajador con seis años de servicio?"
    )
    mv.ask(
        c5,
        "¿Qué dice la ley de Michoacán sobre el registro sanitario de huertas de aguacate para exportación?",
    )
    run = mv.post("/compare/runs", {
        "query": "¿Cuál es el plazo máximo que puede pactarse en un contrato de arrendamiento?",
        "jurisdiction_ids": [MICH, JAL, GTO], "persona": "general", "language": "es",
    })  # fmt: skip
    for _ in range(240):
        st = mv.get(f"/compare/runs/{run['id']}")
        if st.get("status") not in ("queued", "running"):
            break
        time.sleep(5)
    say(f"comparación Michoacán/Jalisco/Guanajuato: {st.get('status')}")

    # ── 6. The labour matter's one-page key-points sheet (last: it reads everything above) ──────────
    sheet = mv.stream(f"/matters/{lab}/cheatsheets/stream", {"language": "es"})
    say(f"hoja de puntos clave: {sheet.get('event')} {str(sheet)[:160]}")
    (ROOT / ".run").mkdir(exist_ok=True)
    (ROOT / ".run" / "demo-michoacan.log").write_text("\n".join(LOG) + "\n", encoding="utf-8")
    say(f"listo. FED={FED} MICH={MICH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
