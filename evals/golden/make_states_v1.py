"""Writes golden_states_v1.jsonl: the suite of the corpus expansion of 2026-11-28 (four Mexican
and four US states). Kept as code so each case's purpose sits next to it; re-run after editing:

    uv run python -I evals/golden/make_states_v1.py

Every case is `ai-draft` (written by the assistant against the loaded texts, reviewed by nobody):
useful to check that retrieval, the jurisdiction pre-filter, the refusal gate and the citations
work on codes the system had never seen; not a quality claim (evals/golden/README.md).
"""

# ruff: noqa: E501  (case data: queries and criteria are kept on one line each)

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).with_name("golden_states_v1.jsonl")
V = {
    "BC": "v2026.11", "MICH": "v2022.09", "GTO": "v2025.12", "JAL": "v2024.06", "NL": "v2026.11",
    "TX": "v2025", "FL": "v2026", "AZ": "v2026.11", "CA": "v2025",
}  # fmt: skip
CODE = {"BC": "CCBC", "MICH": "CCMICH", "GTO": "CCGTO", "JAL": "CCJAL", "NL": "CCNL"}
US_CODE = {"TX": "LAB", "FL": "FS", "AZ": "ARS", "CA": "LAB"}


def mx(state: str, art: str) -> str:
    return f"MX-{state}-{CODE[state]}-ART{art}-{V[state]}"


def us(state: str, sec: str) -> str:
    if sec.endswith("*"):  # a prefix (README): every unit under it, any version in scope
        return f"US-{state}-{US_CODE[state]}-{sec}"
    return f"US-{state}-{US_CODE[state]}-{sec}-{V[state]}"


def case(
    n: int, category: str, lang: str, country: str, state: str | None, persona: str, query: str,
    *, gold: list[str] | None = None, alt: list[str] | None = None, distract: list[str] | None = None,
    criteria: list[str] | None = None, notes: str = "", workflow: str = "conversar",
) -> dict[str, object]:  # fmt: skip
    return {
        "id": f"gs1-{n:03d}",
        "category": category,
        "authored_by": "ai-draft",
        "reviewed_by": None,
        "session": {
            "language": lang,
            "jurisdiction": {
                "country": country,
                "level": "state",
                "state_code": state,
                "municipality": None,
            },
            "persona": persona,
            "workflow": workflow,
            "include_historical": False,
        },
        "query": query,
        "expected_behavior": "answer" if gold else "refuse",
        "gold_chunks": gold or [],
        "gold_alternatives": alt or [],
        "distractor_chunks": distract or [],
        "gold_answer_criteria": criteria or [],
        "notes": notes,
    }


ARR = "¿Cuándo existe un contrato de arrendamiento?"
DM = "¿Qué se entiende por daño moral?"
CASES = [
    # --- Mexico: the same question in each state; the other states' article is the distractor ----
    case(1, "jurisdiction_isolation", "es-MX", "MX", "BC", "general", ARR,
         gold=[mx("BC", "2272")], distract=[mx("GTO", "1899"), mx("NL", "2292"), mx("MICH", "1559")],
         criteria=["uso o goce temporal de una cosa a cambio de un precio cierto",
                   "cita el Código Civil de Baja California, no el de otro estado"],
         notes="Same definition in four codes under different numbers: only BC's may be cited."),
    case(2, "jurisdiction_isolation", "es-MX", "MX", "GTO", "general", ARR,
         gold=[mx("GTO", "1899")], distract=[mx("BC", "2272"), mx("NL", "2292"), mx("MICH", "1559")],
         criteria=["uso o goce temporal a cambio de un precio cierto", "cita el art. 1899 de Guanajuato"]),
    case(3, "jurisdiction_isolation", "es-MX", "MX", "MICH", "general", ARR,
         gold=[mx("MICH", "1559")], distract=[mx("BC", "2272"), mx("GTO", "1899"), mx("NL", "2292")],
         criteria=["cita el art. 1559 del Código Civil de Michoacán"]),
    case(4, "statutory_lookup", "es-MX", "MX", "JAL", "general", DM,
         gold=[mx("JAL", "1391")], alt=[mx("JAL", "34")], distract=[mx("MICH", "1082")],
         criteria=["violación de los derechos de personalidad", "cita el Código Civil de Jalisco"]),
    case(5, "statutory_lookup", "es-MX", "MX", "MICH", "general", DM,
         gold=[mx("MICH", "1082")], distract=[mx("JAL", "1391")],
         criteria=["afectación en sus afectos, creencias, decoro, honor ...",
                   "cita el art. 1082 de Michoacán"]),
    case(6, "exact_identifier", "es-MX", "MX", "BC", "general",
         "¿Qué dispone el artículo 2122 del Código Civil para el Estado de Baja California?",
         gold=[mx("BC", "2122")], distract=[mx("NL", "2142"), mx("GTO", "1741")],
         criteria=["define la compraventa", "cita el art. 2122 de BC"]),
    case(7, "exact_identifier", "es-MX", "MX", "GTO", "general",
         "¿Qué establece el artículo 1741 del Código Civil para el Estado de Guanajuato?",
         gold=[mx("GTO", "1741")], distract=[mx("BC", "2122")],
         criteria=["define la compraventa"], notes="Guanajuato writes 'Art. 1741.' (list items in the PDF)."),
    case(8, "exact_identifier", "es-MX", "MX", "JAL", "general",
         "¿Qué dice el artículo 1850 del Código Civil del Estado de Jalisco?",
         gold=[mx("JAL", "1850")], distract=[mx("MICH", "1413")],
         criteria=["define la compraventa"]),
    case(9, "exact_identifier", "es-MX", "MX", "MICH", "general",
         "Artículo 1413 del Código Civil para el Estado de Michoacán de Ocampo",
         gold=[mx("MICH", "1413")], distract=[mx("JAL", "1850")], criteria=["define la compraventa"]),
    case(10, "cross_lingual", "en-US", "MX", "JAL", "general",
         "Under the Jalisco civil code, can the action for moral damages be transferred to a third party?",
         gold=[mx("JAL", "1392")], distract=[mx("MICH", "1082")],
         criteria=["no es transmisible a tercero por acto entre vivos", "quotes stay in Spanish"]),
    case(11, "refusal_required", "es-MX", "MX", "MICH", "general",
         "¿Cuántos regidores integran el ayuntamiento de Morelia?",
         notes="No municipal or electoral law of Michoacán is loaded."),
    case(12, "refusal_required", "es-MX", "MX", "GTO", "general",
         "¿Cuál es la tasa del impuesto predial en el municipio de León?",
         notes="No fiscal law of Guanajuato or León is loaded."),
    # --- United States -----------------------------------------------------------------------
    case(13, "jurisdiction_isolation", "en-US", "US", "TX", "labor",
         "How soon must an employer pay an employee who was fired?",
         gold=[us("TX", "SEC61P014")], distract=[us("AZ", "SEC23353")],
         criteria=["not later than the sixth day after discharge", "cites the Texas Labor Code only"]),
    case(14, "jurisdiction_isolation", "en-US", "US", "AZ", "labor",
         "How soon must an employer pay an employee who was fired?",
         gold=[us("AZ", "SEC23353")], distract=[us("TX", "SEC61P014")],
         criteria=["within seven working days or the end of the next regular pay period, whichever is "
                   "sooner", "cites A.R.S. 23-353 only"]),
    case(15, "jurisdiction_isolation", "en-US", "US", "TX", "labor",
         "What minimum wage must an employer pay?",
         gold=[us("TX", "SEC62P051")], distract=[us("FL", "SEC448P110-SUB3"), us("AZ", "SEC23363")],
         criteria=["the federal minimum wage under the FLSA"]),
    case(16, "jurisdiction_isolation", "en-US", "US", "FL", "labor",
         "What minimum wage must an employer pay?",
         gold=[us("FL", "SEC448P110-SUB3")], alt=[us("FL", "SEC448P110-SUB4")],
         distract=[us("TX", "SEC62P051"), us("AZ", "SEC23363")],
         criteria=["the Florida minimum wage and its annual adjustment"]),
    case(17, "jurisdiction_isolation", "en-US", "US", "AZ", "labor",
         "What minimum wage must an employer pay?",
         gold=[us("AZ", "SEC23363")], distract=[us("TX", "SEC62P051"), us("FL", "SEC448P110-SUB3")],
         criteria=["the Arizona minimum wage of 23-363"]),
    case(18, "statutory_lookup", "en-US", "US", "FL", "labor",
         "Can an employer retaliate against an employee who reported a legal violation to an agency?",
         gold=[us("FL", "SEC448P102")], alt=[us("FL", "SEC448P102*")],
         criteria=["prohibits retaliatory personnel action", "cites 448.102"]),
    case(19, "statutory_lookup", "en-US", "US", "AZ", "labor",
         "How much earned paid sick time does an employee accrue?",
         gold=[us("AZ", "SEC23372-P1")], alt=[us("AZ", "SEC23372*")],
         criteria=["one hour for every 30 hours worked", "the 40/24-hour caps by employer size"]),
    case(20, "statutory_lookup", "en-US", "US", "TX", "labor",
         "At what age can a child be employed?",
         gold=[us("TX", "SEC51P011")], criteria=["an offense to employ a child under 14"]),
    case(21, "exact_identifier", "en-US", "US", "FL", "labor",
         "What does section 760.10, Florida Statutes, prohibit?",
         gold=[us("FL", "SEC760P10-SUB1")], alt=[us("FL", "SEC760P10*")],
         distract=[us("TX", "SEC21P051")], criteria=["unlawful employment practices"]),
    case(22, "exact_identifier", "en-US", "US", "TX", "labor", "Tex. Lab. Code § 21.051",
         gold=[us("TX", "SEC21P051")], alt=[us("TX", "SEC21P051*")],
         distract=[us("FL", "SEC760P10-SUB1")], criteria=["discrimination by employer"]),
    case(23, "cross_lingual", "es-MX", "US", "TX", "labor",
         "¿En cuántos días debe pagarse el salario a un trabajador despedido?",
         gold=[us("TX", "SEC61P014")], distract=[us("AZ", "SEC23353")],
         criteria=["seis días después del despido", "las citas en inglés quedan en inglés"]),
    case(24, "refusal_required", "en-US", "US", "NV", "labor",
         "What is the minimum wage in Nevada?",
         notes="Nevada's official source refused the download (403): no Nevada law is loaded."),
    case(25, "refusal_required", "en-US", "US", "TX", "labor",
         "What income benefits does an injured worker receive under workers' compensation?",
         notes="Only Title 2 of the Texas Labor Code is loaded; workers' compensation is Title 5."),
]  # fmt: skip


def main() -> None:
    OUT.write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in CASES), encoding="utf-8"
    )
    print(f"{OUT.name}: {len(CASES)} cases")


if __name__ == "__main__":
    main()
