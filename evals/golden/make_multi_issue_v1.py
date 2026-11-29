# ruff: noqa: E501  (case data: one readable line per criterion)
"""Writes golden_multi_issue_v1.jsonl (ADR-056): questions that ask two distinct things, each with
the units that answer THAT issue (`gold_issues`). All `ai-draft`: written by the assistant against
the loaded corpus on 2026-11-28; a lawyer must review them before any number from them is claimed.

    uv run python evals/golden/make_multi_issue_v1.py
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).with_name("golden_multi_issue_v1.jsonl")
MX = {"country": "MX", "level": "federal", "state_code": None, "municipality": None}


def us(state: str) -> dict[str, object]:
    return {"country": "US", "level": "state", "state_code": state, "municipality": None}


def case(n: int, query: str, issues: list[list[str]], distractors: list[str], *,
         jur: dict[str, object] = MX, lang: str = "es-MX", persona: str = "labor",
         criteria: list[str], notes: str) -> dict[str, object]:  # fmt: skip
    return {
        "id": f"mi1-{n:03d}", "category": "multi_issue", "authored_by": "ai-draft",
        "reviewed_by": None,
        "session": {"language": lang, "jurisdiction": jur, "persona": persona,
                    "workflow": "conversar", "include_historical": False},
        "query": query, "expected_behavior": "answer",
        "gold_chunks": [i[0] for i in issues], "gold_alternatives": [],
        "distractor_chunks": distractors, "gold_answer_criteria": criteria,
        "gold_issues": issues, "notes": notes,
    }  # fmt: skip


LFT = "MX-FED-LFT-"
CASES = [
    case(
        1,
        "Me despidieron sin darme aviso por escrito de la causa. ¿Eso hace injustificado el "
        "despido y cuánto tiempo tengo para demandar?",
        [[f"{LFT}ART47-FRACXV-v2026.11"], [f"{LFT}ART518*"]],
        [f"{LFT}ART516*", f"{LFT}ART519*"],
        criteria=[
            "la falta de aviso escrito presume injustificado el despido (art. 47)",
            "dos meses para demandar por despido (art. 518)",
        ],
        notes="Aviso (art. 47, last paragraphs, stored inside fracc. XV) and prescription (art. 518).",
    ),
    case(
        2,
        "¿Cuántos días de vacaciones me tocan en mi primer año y cuánto es la prima vacacional?",
        [[f"{LFT}ART76*"], [f"{LFT}ART80*"]],
        [f"{LFT}ART77*", f"{LFT}ART81*"],
        criteria=["doce días el primer año (art. 76)", "prima no menor de 25 % (art. 80)"],
        notes="Two neighbouring articles of the same chapter.",
    ),
    case(
        3,
        "¿Cuándo se paga el aguinaldo y cómo se pagan las horas extra?",
        [[f"{LFT}ART87*"], [f"{LFT}ART67*", f"{LFT}ART68*"]],
        [f"{LFT}ART66*", f"{LFT}ART88*"],
        criteria=[
            "antes del 20 de diciembre, quince días de salario (art. 87)",
            "las horas extra se pagan al doble, y al triple pasadas nueve (arts. 67-68)",
        ],
        notes="Two chapters: aguinaldo and jornada extraordinaria.",
    ),
    case(
        4,
        "¿Cuál es la jornada máxima nocturna y cuántos días de descanso por semana tengo?",
        [[f"{LFT}ART61*"], [f"{LFT}ART69*"]],
        [f"{LFT}ART60*", f"{LFT}ART71*"],
        criteria=[
            "siete horas la nocturna (art. 61)",
            "un día de descanso por cada seis (art. 69)",
        ],
        notes="Jornada and descanso semanal.",
    ),
    case(
        5,
        "Si me despiden sin causa, ¿qué indemnización me corresponde y además tengo derecho a "
        "prima de antigüedad?",
        [[f"{LFT}ART48*", f"{LFT}ART50*"], [f"{LFT}ART162*"]],
        [f"{LFT}ART49*", f"{LFT}ART161*"],
        criteria=[
            "tres meses de salario e indemnización (arts. 48, 50)",
            "doce días por año de servicios (art. 162)",
        ],
        notes="Indemnización and prima de antigüedad sit in different títulos.",
    ),
    case(
        6,
        "Estoy embarazada: ¿cuántas semanas de descanso me corresponden y me pueden asignar "
        "trabajos peligrosos?",
        [[f"{LFT}ART170*"], [f"{LFT}ART166*"]],
        [f"{LFT}ART171*", f"{LFT}ART172*"],
        criteria=[
            "seis semanas antes y seis después del parto (art. 170)",
            "no se pueden asignar labores peligrosas o insalubres (art. 166)",
        ],
        notes="Two rights of the same chapter, different articles.",
    ),
    case(
        7,
        "¿Qué es un contrato de arrendamiento y qué obligaciones tiene el arrendador?",
        [["MX-FED-CCF-ART2398*"], ["MX-FED-CCF-ART2412*"]],
        ["MX-FED-CCF-ART2425*", "MX-NL-CCNL-ART2292*"],
        persona="general",
        criteria=["definición (CCF 2398)", "obligaciones del arrendador (CCF 2412)"],
        notes="Definition and the landlord's duties; the tenant's duties (2425) are a distractor.",
    ),
    case(
        8,
        "¿La Constitución fija una jornada máxima de trabajo y reconoce el derecho de huelga?",
        [
            ["MX-FED-CPEUM-ART123-APARTADOA-FRACI-v2026.11"],
            ["MX-FED-CPEUM-ART123-APARTADOA-FRACXVII*"],
        ],
        ["MX-FED-CPEUM-ART123-APARTADOB-FRACI-v2026.11", f"{LFT}ART61*"],
        persona="general",
        criteria=[
            "ocho horas (art. 123-A-I)",
            "huelgas y paros reconocidos (art. 123-A-XVII/XVIII)",
        ],
        notes="Two fracciones of apartado A; apartado B's fracción I is the classic confusion.",
    ),
    case(
        9,
        "When must an employer pay final wages to a fired employee, and what penalty applies if "
        "it pays late?",
        [["US-CA-LAB-SEC201*"], ["US-CA-LAB-SEC203*"]],
        ["US-TX-LAB-SEC61P014*", "US-AZ-ARS-SEC23353*", "US-CA-LAB-SEC202*"],
        jur=us("CA"),
        lang="en-US",
        persona="general",
        criteria=["immediately at discharge (§ 201)", "waiting-time penalty up to 30 days (§ 203)"],
        notes="California; the quit rule (§ 202) and other states' rules are distractors.",
    ),
    case(
        10,
        "In Texas, when must final pay be given to a fired employee, and how often must an "
        "employer pay wages?",
        [["US-TX-LAB-SEC61P014*"], ["US-TX-LAB-SEC61P011*"]],
        ["US-CA-LAB-SEC201*", "US-AZ-ARS-SEC23353*"],
        jur=us("TX"),
        lang="en-US",
        persona="general",
        criteria=[
            "within six days of discharge (§ 61.014)",
            "at least monthly or twice monthly (§ 61.011)",
        ],
        notes="Texas Payday Law, two sections.",
    ),
    case(
        11,
        "When must an Arizona employer pay a discharged employee, and what can the employee "
        "recover if the wages are not paid?",
        [["US-AZ-ARS-SEC23353*"], ["US-AZ-ARS-SEC23355*"]],
        ["US-CA-LAB-SEC203*", "US-TX-LAB-SEC61P014*"],
        jur=us("AZ"),
        lang="en-US",
        persona="general",
        criteria=[
            "within seven working days or the end of the next pay period (23-353)",
            "treble the unpaid wages (23-355)",
        ],
        notes="Arizona; California's waiting-time penalty is the distractor.",
    ),
    case(
        12,
        "En California, ¿cuándo debe pagarse el salario final a un trabajador que renuncia y "
        "qué sanción hay si se paga tarde?",
        [["US-CA-LAB-SEC202*"], ["US-CA-LAB-SEC203*"]],
        ["US-CA-LAB-SEC201*", "US-TX-LAB-SEC61P014*"],
        jur=us("CA"),
        persona="general",
        criteria=["72 horas, o de inmediato con aviso de 72 horas (§ 202)", "penalidad (§ 203)"],
        notes="Cross-lingual: a Spanish question over the English Labor Code.",
    ),
]

if __name__ == "__main__":
    OUT.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in CASES), "utf-8")
    print(f"wrote {len(CASES)} cases to {OUT.name}")
