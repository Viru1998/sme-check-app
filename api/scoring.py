"""
Scoring for the API.

Built on the app's top-level scoring.py, so the API and the Streamlit app give
the same weighted score for the same answers. Data comes from
data/questions.yml and data/combined_priority.csv, loaded once at import.

`gaps()` is per question: every unanswered or "no" question, with its
Subcategory's combined_score as its weight. Under any-tick semantics a
Subcategory with any ticked question counts as covered, so each gap carries
`subcategory_covered` to tell a real gap from an unticked question in an
already-covered Subcategory.

`DATA_VERSION` identifies the exact question set and priority table in use.
Each saved assessment records it, so a stored score can be traced to the data
that produced it after either file is refreshed.
"""

import hashlib
from pathlib import Path

import yaml

import scoring as core

QUESTIONS_FILE = Path(__file__).resolve().parent.parent / "data" / "questions.yml"

_QUESTION_SET: dict = yaml.safe_load(QUESTIONS_FILE.read_text(encoding="utf-8"))
_PRIORITY = core.load_priority()

QUESTIONS: list[dict] = _QUESTION_SET["items"]
QUESTION_IDS: frozenset[str] = frozenset(q["id"] for q in QUESTIONS)


def file_digest(path: Path, length: int = 8) -> str:
    """Short SHA-256 of a file, with CRLF normalised so Windows and Linux agree."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:length]


# e.g. "q1a2b3c4d-p5e6f7a8b": q = questions.yml, p = combined_priority.csv.
DATA_VERSION: str = f"q{file_digest(QUESTIONS_FILE)}-p{file_digest(core.PRIORITY_FILE)}"


def score(answers: dict[str, bool]) -> float:
    """Threat-weighted coverage from 0 to 100, as shown in the app's headline."""
    result = core.score_assessment(answers, _QUESTION_SET, _PRIORITY)
    return float(result["weighted_pct"])


def gaps(answers: dict[str, bool]) -> list[dict]:
    """Unanswered or "no" questions, highest weight first.

    Each entry has question_id, text, subcategory, weight (the Subcategory's
    combined_score) and subcategory_covered. Ties are broken as in the app:
    threat weight (weighted_coverage) descending, then Subcategory ID, then
    questions.yml order.
    """
    covered = {q["csf_subcategory"] for q in QUESTIONS if answers.get(q["id"], False)}
    rows = []
    for q in QUESTIONS:
        if answers.get(q["id"], False):
            continue
        sub = q["csf_subcategory"]
        rows.append(
            {
                "question_id": q["id"],
                "text": q["text"],
                "subcategory": sub,
                "weight": float(_PRIORITY.at[sub, "combined_score"]),
                "subcategory_covered": sub in covered,
                "_threat": float(_PRIORITY.at[sub, "weighted_coverage"]),
            }
        )
    # sorted() is stable, so questions.yml order is kept within a Subcategory.
    rows.sort(key=lambda r: (-r["weight"], -r["_threat"], r["subcategory"]))
    for row in rows:
        del row["_threat"]
    return rows
