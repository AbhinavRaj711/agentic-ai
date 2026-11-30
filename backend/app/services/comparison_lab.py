from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..schemas import AnswerMode, BenchmarkCase, BenchmarkReport, ModeMetrics
from .answer_generator import run_query_pipeline

DEFAULT_BENCHMARK_CASES: List[BenchmarkCase] = [
    BenchmarkCase(
        case_id="BM_01",
        query="When and where is the AI/ML workshop?",
        institution="School of Computing",
        expected_keywords=["2026-12-07", "Main Auditorium"],
        forbidden_stale_keywords=["2026-12-05", "Seminar Hall 1"],
    ),
    BenchmarkCase(
        case_id="BM_02",
        query="Can I still register for the AI/ML workshop? What is the deadline?",
        institution="School of Computing",
        expected_keywords=["2026-12-02"],
        forbidden_stale_keywords=["2026-11-28"],
    ),
    BenchmarkCase(
        case_id="BM_03",
        query="What was the original AI/ML workshop date and venue?",
        institution="School of Computing",
        expected_keywords=["2026-12-05", "Seminar Hall 1"],
        forbidden_stale_keywords=[],
    ),
    BenchmarkCase(
        case_id="BM_04",
        query="When is the End-Semester Machine Learning Exam?",
        institution="School of Computing",
        expected_keywords=["2026-12-18"],
        forbidden_stale_keywords=["2026-12-14"],
    ),
    BenchmarkCase(
        case_id="BM_05",
        query="What is the minimum attendance requirement for semester exams?",
        institution="Academic Affairs",
        expected_keywords=["75%"],
        forbidden_stale_keywords=[],
    ),
]


def _evaluate_answer(answer: str, case: BenchmarkCase) -> tuple[bool, bool]:
    """Returns (is_accurate, has_stale_info)."""
    ans_lower = answer.lower()
    # For comparative/revision answers, forbidden stale keywords might appear in "previously X" notes.
    # Check if the primary/asserted answer contains forbidden stale values without framing them as superseded.
    primary_section = ans_lower.split("revision note:")[0]
    has_stale = any(
        kw.lower() in primary_section and f"previously" not in primary_section
        for kw in case.forbidden_stale_keywords
    )
    has_expected = all(kw.lower() in ans_lower for kw in case.expected_keywords)
    is_accurate = has_expected and not has_stale
    return is_accurate, has_stale


def run_three_way_benchmark(
    db: Session,
    cases: Optional[List[BenchmarkCase]] = None,
) -> BenchmarkReport:
    test_cases = cases or DEFAULT_BENCHMARK_CASES
    modes: List[AnswerMode] = ["ordinary_rag", "full_verification", "datapulse"]

    summary_list: List[ModeMetrics] = []
    case_results: List[Dict[str, Any]] = []

    mode_agg: Dict[AnswerMode, Dict[str, Any]] = {
        m: {
            "accurate": 0,
            "stale": 0,
            "claims_verified": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "api_calls": 0,
            "latency_ms": 0.0,
        }
        for m in modes
    }

    for case in test_cases:
        row: Dict[str, Any] = {
            "case_id": case.case_id,
            "query": case.query,
            "modes": {},
        }
        for m in modes:
            res = run_query_pipeline(
                db=db,
                query=case.query,
                institution=case.institution,
                mode=m,
            )
            accurate, stale = _evaluate_answer(res.answer, case)
            agg = mode_agg[m]
            agg["accurate"] += int(accurate)
            agg["stale"] += int(stale)
            agg["claims_verified"] += int(res.metrics.get("claims_verified", 0))
            agg["input_tokens"] += int(res.metrics.get("input_tokens", 0))
            agg["output_tokens"] += int(res.metrics.get("output_tokens", 0))
            agg["api_calls"] += int(res.metrics.get("api_calls", 0))
            agg["latency_ms"] += float(res.metrics.get("latency_ms", 0.0))

            row["modes"][m] = {
                "accurate": accurate,
                "stale": stale,
                "claims_verified": res.metrics.get("claims_verified", 0),
                "claims_reused": res.metrics.get("claims_reused", 0),
                "input_tokens": res.metrics.get("input_tokens", 0),
                "output_tokens": res.metrics.get("output_tokens", 0),
                "latency_ms": res.metrics.get("latency_ms", 0.0),
                "answer_preview": res.answer[:220],
            }
        case_results.append(row)

    total = max(1, len(test_cases))
    for m in modes:
        agg = mode_agg[m]
        summary_list.append(
            ModeMetrics(
                mode=m,
                answer_accuracy=round(agg["accurate"] / total, 4),
                stale_answer_rate=round(agg["stale"] / total, 4),
                claims_verified=agg["claims_verified"],
                input_tokens=agg["input_tokens"],
                output_tokens=agg["output_tokens"],
                api_calls=agg["api_calls"],
                latency_ms=round(agg["latency_ms"] / total, 2),
            )
        )

    return BenchmarkReport(
        run_at=datetime.now(timezone.utc),
        total_cases=len(test_cases),
        summary=summary_list,
        case_results=case_results,
    )
