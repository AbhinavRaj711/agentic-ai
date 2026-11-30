from __future__ import annotations

import re
from typing import List, Optional, Tuple

from ..schemas import QueryIntent
from .llm_client import LLMClient

ATTRIBUTE_KEYWORDS = {
    "date": ("when", "date", "day", "schedule", "rescheduled", "postponed"),
    "venue": ("where", "venue", "hall", "room", "location", "auditorium", "place"),
    "deadline": ("deadline", "last date", "closes", "register", "registration", "apply", "submit"),
    "registration_status": ("still register", "can i register", "registration open", "registration closed"),
    "time": ("time", "timing", "hour", "am", "pm"),
    "fee": ("fee", "cost", "price", "stipend", "package"),
    "eligibility": ("eligible", "eligibility", "who can", "criteria"),
    "minimum_attendance": ("attendance", "minimum attendance", "percent", "%"),
}


def analyze_intent_deterministic(query: str, known_subjects: Optional[List[str]] = None) -> QueryIntent:
    q = query.strip()
    ql = q.lower()

    # Determine intent
    if any(p in ql for p in ("changed", "difference", "diff", "compare", "between the old and new", "what updated", "revised")):
        intent = "COMPARATIVE"
        requires_current = True
    elif any(p in ql for p in ("was the original", "originally", "previously", "old ", "used to be", "earlier notice", "history")):
        intent = "HISTORICAL"
        requires_current = False
    elif any(p in ql for p in ("likely", "predict", "forecast", "probability", "will it be postponed")):
        intent = "PREDICTIVE"
        requires_current = True
    elif any(p in ql for p in ("explain", "overview", "describe", "tell me about", "what is the")):
        # Distinguish "what is the current date" vs "explain the workshop"
        if any(k in ql for k in ("when", "where", "deadline", "date", "venue", "fee", "can i", "attendance", "current")):
            intent = "CURRENT"
            requires_current = True
        else:
            intent = "GENERAL"
            requires_current = True
    else:
        intent = "CURRENT"
        requires_current = True

    # Extract required attributes
    required_attrs: List[str] = []
    for attr, kws in ATTRIBUTE_KEYWORDS.items():
        if any(kw in ql for kw in kws):
            required_attrs.append(attr)

    # Match known subjects from ledger
    entities: List[str] = []
    if known_subjects:
        for subj in known_subjects:
            tokens = [t for t in re.split(r"[\s/\-]+", subj.lower()) if len(t) > 2]
            if subj.lower() in ql or (tokens and sum(1 for t in tokens if t in ql) >= max(1, len(tokens) // 2)):
                if subj not in entities:
                    entities.append(subj)

    # Context inference
    if "register" in ql or "apply" in ql:
        ctx = "registration eligibility and deadline"
    elif "exam" in ql:
        ctx = "examination attendance and schedule"
    elif "when" in ql or "where" in ql:
        ctx = "attending the scheduled event"
    elif intent == "COMPARATIVE":
        ctx = "auditing document changes"
    elif intent == "HISTORICAL":
        ctx = "reviewing historical record"
    else:
        ctx = "verifying institutional information"

    return QueryIntent(
        intent=intent,
        entities=entities,
        required_attributes=required_attrs,
        decision_context=ctx,
        requires_current_evidence=requires_current,
    )


def analyze_intent(
    query: str,
    known_subjects: Optional[List[str]] = None,
    llm_client: Optional[LLMClient] = None,
) -> Tuple[QueryIntent, int, int, int]:
    client = llm_client or LLMClient()
    if client.is_external_enabled():
        sys_prompt = (
            "Classify the user query intent for an institutional evidence verification system. "
            "Return JSON with keys: intent (CURRENT|HISTORICAL|COMPARATIVE|PREDICTIVE|GENERAL), "
            "entities (list of strings), required_attributes (list of strings), "
            "decision_context (string), requires_current_evidence (boolean)."
        )
        data, in_tok, out_tok, calls = client.generate_json(sys_prompt, f"Query: {query}")
        if isinstance(data, dict):
            try:
                parsed = QueryIntent.model_validate(data)
                return parsed, in_tok, out_tok, calls
            except Exception:
                pass

    return analyze_intent_deterministic(query, known_subjects), 0, 0, 0
