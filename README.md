# Legal AI Assistant

> **Legal research for Mexico and the United States that shows its sources, and says no when it has none.**

[![CI](https://github.com/OctavioPB/Legal_AI_Assistant/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/OctavioPB/Legal_AI_Assistant/actions/workflows/ci.yml)
![Status: Demo stage](https://img.shields.io/badge/status-Demo%20stage-C8982A?style=flat-square)
![Python 3.12](https://img.shields.io/badge/Python%203.12-003366?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-003366?style=flat-square)
![Next.js 16](https://img.shields.io/badge/Next.js%2016-003366?style=flat-square)
![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL%2016%20%2B%20pgvector-003366?style=flat-square)
![Ollama](https://img.shields.io/badge/Ollama-003366?style=flat-square)
![License: Proprietary](https://img.shields.io/badge/license-Proprietary-555555?style=flat-square)

An AI research assistant for law firms, built so that it cannot assert law it did not retrieve. Every legal claim carries a citation that code has checked against the text of the law. When the sources do not support an answer, the system refuses, and the refusal is written by the system, not by the AI model.

![A conversation with three citations checked against the statute text](docs/img/conversar.png)

## The problem

General AI assistants write convincing legal answers and sometimes invent the law behind them. For a lawyer, one false citation can cost a case or a reputation, and checking every reference by hand cancels the time saved. Client files add a second concern: they should not leave the firm.

## What it does

| Feature | What it gives you |
|---|---|
| **Cited answers** | Each legal claim linked to the article that supports it |
| **Research files** | A structured, printable document with its sources |
| **Case sparring** | An opposing counsel to test your arguments, under the same citation rules |
| **Brief review** | Checks whether each citation in a document exists, is in force and is quoted exactly |
| **Verification receipt** | What code checked, and what it did not |
| **Reform alerts** | Notice when a law your work relies on is amended |
| **Matters and documents** | Case files with your own contracts and rulings, visible only to the people you choose |
| **Private and bilingual** | Runs on one machine with local models, in Spanish and English |

### The rules it cannot break

| Rule | How it is enforced |
|---|---|
| No legal claim without a source | Code rejects any citation the model was not shown |
| Quotes must be exact | Each one is compared with the original text |
| No evidence, no answer | A threshold refuses before the model is called |
| One firm never sees another's data | Isolation inside the database, covered by tests |
| Jurisdictions never mix | A filter built from a closed list, applied before the search |

## See it in action

The case shown is fictional. The interface is in Spanish here; English is one click away.

| | |
|---|---|
| ![Source viewer](docs/img/source-viewer.png)<br>**The source**, open on the cited passage | ![Verification receipt](docs/img/constancia.png)<br>**The receipt:** what was checked and what was not |
| ![Brief review](docs/img/verificar.png)<br>**Brief review**, citation by citation | ![Reform alerts](docs/img/reformas.png)<br>**Reform alerts** for work in progress |

The [full tour](docs/product/TOUR.md) covers every screen.

## How it works

```mermaid
flowchart LR
    A[Question] --> B[Limit to the<br/>jurisdiction]
    B --> C[Search the<br/>law]
    C --> D{Enough<br/>evidence?}
    D -->|no| R[System refuses]
    D -->|yes| E[AI model writes<br/>with sources]
    E --> F{Citations<br/>verified by code?}
    F -->|no, after one retry| R
    F -->|yes| G[Answer with<br/>its sources]
```

## Quick start

On Windows, one command installs what is missing (it asks first), loads the laws, creates a demo user and opens the app:

```powershell
git clone https://github.com/OctavioPB/Legal_AI_Assistant.git
cd Legal_AI_Assistant
powershell -ExecutionPolicy Bypass -File scripts\dev-up.ps1
```

For other systems and troubleshooting, see the [demo guide](docs/operations/LOCAL_DEMO.md).

## Built with

Python · FastAPI · Next.js · TypeScript · PostgreSQL with pgvector · Ollama (Gemma, Qwen) · Claude (optional) · Tesseract OCR

## Status and limits

- **Coverage:** 345 laws in force, 259 Mexican and 86 from the U.S. Case law is not loaded. See [coverage by jurisdiction](docs/product/CORPUS.md).
- **Measured on the main internal suite (9 December 2026):** 57 of 57 citations valid, no mixing of jurisdictions in 25 cases, 3 of 3 correct refusals, and a median of 66 seconds per answer.
- **Read those results with care.** AI drafted the test cases and no lawyer has reviewed them yet. The samples are small.
- **A valid citation is not always the right one.** The system proves where a claim comes from, not that the article governs the case. That judgment belongs to a lawyer.
- Demo stage, with no user pilot. It is not legal advice.

Full figures with their intervals are in [Results](docs/evaluation/RESULTS.md).

## Documentation

| Document | What you will find |
|---|---|
| [Product pitch](docs/product/PITCH.md) | The problem, the solution and why it can be trusted |
| [Tour](docs/product/TOUR.md) | Every screen explained |
| [Corpus](docs/product/CORPUS.md) | Which laws are loaded, and how they stay current |
| [Results](docs/evaluation/RESULTS.md) | Measurements and known limits |
| [Engineering overview](docs/engineering/OVERVIEW.md) | Architecture, installation, tests and repository map |
| [Decision log](docs/engineering/architecture.md) | Every architecture decision, with options and evidence |
| Academic review, third edition | [English](docs/research/thesis/Thesis-v3.pdf) · [Español](docs/research/thesis/Thesis-v3-esp.pdf) |
| [All documents](docs/README.md) · [Contributing](CONTRIBUTING.md) | Full index and contribution guide |

## License

Proprietary, all rights reserved. See [LICENSE](LICENSE). Any use or copy requires the author's prior written approval.

---

<div align="center">

**OPB** · *From Pipeline to Decision*

[Octavio Pérez Bravo](https://github.com/OctavioPB) · Data & AI Strategy Architect

</div>
