from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from ..schemas import ExtractedClaimSchema
from .ingestion import parse_date_string
from .llm_client import LLMClient

UNCERTAINTY_MARKERS = (
    "tentative",
    "tentatively",
    "expected",
    "likely",
    "subject to change",
    "proposed",
    "may be",
    "approximately",
    "to be confirmed",
    "tbd",
    "tba",
)

DATE_PATTERN = (
    r"([A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]+(?:,?\s+\d{4})?)"
)


def normalize_subject(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", raw.strip(" .,:;-"))
    # Strip leading articles
    cleaned = re.sub(r"^(?:the|a|an)\s+", "", cleaned, flags=re.IGNORECASE)
    return cleaned or "General Notice"


def normalize_value(value: str, default_year: int) -> str:
    parsed = parse_date_string(value, default_year=default_year)
    if parsed:
        return parsed.strftime("%Y-%m-%d")
    return re.sub(r"\s+", " ", value.strip().lower())


def _infer_subject_from_context(sentence: str, doc_title: str) -> str:
    # Check for explicit subject before "will take place" / "is scheduled" / "closes"
    m = re.match(
        r"^(?:the\s+)?([A-Za-z0-9/\-& ]{3,60}?)\s+(?:will\s+take\s+place|is\s+scheduled|has\s+been\s+rescheduled|is\s+postponed|will\s+be\s+held|takes\s+place)",
        sentence.strip(),
        re.IGNORECASE,
    )
    if m:
        return normalize_subject(m.group(1))
    # Otherwise infer from document title (strip "Notice:", "Revised", etc.)
    title_clean = re.sub(
        r"\b(?:revised|updated|original|notice|announcement|schedule|circular|memo|v\d+)\b[:\-]?",
        "",
        doc_title,
        flags=re.IGNORECASE,
    )
    title_clean = re.sub(r"\s+", " ", title_clean).strip(" -:,")
    return title_clean or normalize_subject(doc_title)


def _detect_uncertainty(sentence: str) -> Tuple[bool, Optional[str]]:
    lower = sentence.lower()
    for marker in UNCERTAINTY_MARKERS:
        if marker in lower:
            return True, f"Contains uncertainty marker '{marker}'"
    return False, None


def extract_claims_deterministic(
    text: str,
    doc_title: str,
    document_id: str,
    pages: Optional[List[Tuple[int, str]]] = None,
    reference_year: Optional[int] = None,
) -> List[ExtractedClaimSchema]:
    """
    Deterministic rule-based claim extractor for local demonstration mode.
    Extracts structured factual claims with normalized dates and uncertainty flags.
    """
    year = reference_year or datetime.now(timezone.utc).year
    page_list = pages or [(1, text)]
    claims: List[ExtractedClaimSchema] = []
    seen_keys = set()

    def add_claim(
        claim_type: str,
        subject: str,
        attribute: str,
        value: str,
        original_text: str,
        page_num: int,
        base_conf: float,
        unit: Optional[str] = None,
    ):
        norm_subj = normalize_subject(subject)
        norm_val = normalize_value(value, year)
        display_val = norm_val if re.match(r"^\d{4}-\d{2}-\d{2}$", norm_val) else value.strip(" .")
        uncertain, reason = _detect_uncertainty(original_text)
        conf = max(0.35, min(0.92, base_conf - (0.25 if uncertain else 0.0)))
        key = (norm_subj.lower(), attribute.lower(), norm_val.lower())
        if key in seen_keys:
            return
        seen_keys.add(key)
        claims.append(
            ExtractedClaimSchema(
                claim_type=claim_type,
                subject=norm_subj,
                attribute=attribute,
                value=display_val,
                normalized_value=norm_val,
                unit=unit,
                original_text=original_text.strip(),
                page_number=page_num,
                source_document_id=document_id,
                confidence=round(conf, 2),
                uncertainty_reason=reason,
            )
        )

    default_subject = _infer_subject_from_context(text, doc_title)

    for page_num, page_text in page_list:
        # Split into lines and sentences
        segments = re.split(r"(?<=[.!?])\s+|\n+", page_text)
        for seg in segments:
            seg = seg.strip()
            if len(seg) < 5:
                continue

            subj = _infer_subject_from_context(seg, default_subject)

            # 1. Key-value structured lines: e.g. "Workshop date: December 5", "Venue: Main Auditorium"
            kv_match = re.match(
                r"^[-*•]?\s*([A-Za-z0-9/\- ]{2,45})\s*:\s*(.+)$",
                seg,
            )
            if kv_match:
                raw_key, raw_val = kv_match.group(1).strip(), kv_match.group(2).strip(" .")
                lk = raw_key.lower()
                if any(k in lk for k in ("published", "issued on", "notice date", "dated")):
                    continue  # metadata, not an event/policy claim
                if "deadline" in lk or "last date" in lk or "closes" in lk:
                    add_claim("registration_deadline", subj, "deadline", raw_val, seg, page_num, 0.90)
                    continue
                if "venue" in lk or "location" in lk or "hall" in lk or "room" in lk:
                    add_claim("event_venue", subj, "venue", raw_val, seg, page_num, 0.90)
                    continue
                if "date" in lk or "schedule" in lk:
                    ctype = "exam_date" if "exam" in lk or "exam" in subj.lower() else "event_date"
                    add_claim(ctype, subj, "date", raw_val, seg, page_num, 0.90)
                    continue
                if "time" in lk or "timing" in lk:
                    add_claim("event_time", subj, "time", raw_val, seg, page_num, 0.88)
                    continue
                if "fee" in lk or "cost" in lk or "price" in lk:
                    add_claim("fee", subj, "fee", raw_val, seg, page_num, 0.88)
                    continue
                if "eligibility" in lk or "eligible" in lk:
                    add_claim("eligibility", subj, "eligibility", raw_val, seg, page_num, 0.86)
                    continue
                if "status" in lk or "registration" in lk:
                    add_claim("status", subj, "status", raw_val, seg, page_num, 0.86)
                    continue
                if "attendance" in lk or "policy" in lk or "requirement" in lk:
                    add_claim("policy_rule", subj, lk.replace(" ", "_"), raw_val, seg, page_num, 0.85)
                    continue

            # 2. Prose event date: "will take place on <DATE>" / "scheduled for <DATE>" / "rescheduled to <DATE>"
            date_m = re.search(
                rf"(?:will\s+take\s+place\s+on|is\s+scheduled\s+(?:for|on)|rescheduled\s+to|postponed\s+to|held\s+on|starts\s+on)\s+{DATE_PATTERN}",
                seg,
                re.IGNORECASE,
            )
            if date_m:
                ctype = "exam_date" if "exam" in seg.lower() or "exam" in subj.lower() else "event_date"
                add_claim(ctype, subj, "date", date_m.group(1), seg, page_num, 0.88)

            # 3. Prose venue: "in <Venue>" / "at <Venue>"
            venue_m = re.search(
                r"(?:in|at)\s+(?:the\s+)?((?:Seminar\s+Hall\s*\d+|Main\s+Auditorium|Room\s+[A-Z0-9\-]+|Auditorium|Lecture\s+Hall\s*[A-Z0-9\-]*|Lab\s*[A-Z0-9\-]+|Conference\s+Room\s*[A-Z0-9\-]*|Online\s*\([^)]+\)|Online|Virtual\s+Portal))",
                seg,
                re.IGNORECASE,
            )
            if venue_m:
                add_claim("event_venue", subj, "venue", venue_m.group(1).strip(), seg, page_num, 0.87)

            # 4. Prose registration deadline: "Registration closes on <DATE>" / "apply by <DATE>"
            reg_m = re.search(
                rf"(?:registration\s+(?:closes|ends|deadline\s+is|extended\s+to)|last\s+date\s+(?:to\s+(?:register|apply|submit)\s+is|is)|apply\s+(?:by|before)|submit\s+(?:by|before))\s+(?:on\s+)?{DATE_PATTERN}",
                seg,
                re.IGNORECASE,
            )
            if reg_m:
                add_claim("registration_deadline", subj, "deadline", reg_m.group(1), seg, page_num, 0.89)

            # 5. Registration status: "registration is open/closed"
            reg_stat_m = re.search(
                r"registration\s+(?:is\s+)?(?:now\s+)?(open|closed|paused|extended)",
                seg,
                re.IGNORECASE,
            )
            if reg_stat_m:
                add_claim("registration_status", subj, "registration_status", reg_stat_m.group(1).capitalize(), seg, page_num, 0.85)

            # 6. Policy / percentage rules: e.g. "minimum attendance requirement is 75%"
            pct_m = re.search(
                r"(minimum\s+attendance(?:\s+requirement)?|passing\s+(?:marks|score|grade)|minimum\s+cgpa)\s+(?:is|has\s+been\s+set\s+to|changed\s+to|updated\s+to)?\s*(\d+(?:\.\d+)?%?)",
                seg,
                re.IGNORECASE,
            )
            if pct_m:
                attr = pct_m.group(1).lower().replace(" ", "_")
                val = pct_m.group(2)
                unit = "%" if val.endswith("%") else None
                add_claim("policy_rule", subj, attr, val, seg, page_num, 0.86, unit=unit)

            # 7. Fee / stipend / package amounts
            fee_m = re.search(
                r"(?:registration\s+fee|fee|stipend|package|ctc)\s+(?:is|of)\s+((?:INR|Rs\.?|USD|\$)\s*[\d,]+(?:\.\d+)?(?:\s*(?:LPA|per\s+month))?)",
                seg,
                re.IGNORECASE,
            )
            if fee_m:
                add_claim("fee", subj, "fee", fee_m.group(1).strip(), seg, page_num, 0.84)

    return claims


def extract_claims(
    text: str,
    doc_title: str,
    document_id: str,
    pages: Optional[List[Tuple[int, str]]] = None,
    llm_client: Optional[LLMClient] = None,
    reference_year: Optional[int] = None,
) -> Tuple[List[ExtractedClaimSchema], int, int, int]:
    """
    Extract claims using configured LLM (if enabled) with Pydantic validation,
    falling back to deterministic extraction when in local mode or on failure.
    Returns (claims, input_tokens, output_tokens, api_calls).
    """
    client = llm_client or LLMClient()
    if client.is_external_enabled():
        sys_prompt = (
            "Extract individual factual claims from the institutional document. "
            "Return a JSON array of objects with keys: claim_type, subject, attribute, value, "
            "unit (nullable), original_text, page_number, confidence (0.0-1.0), uncertainty_reason (nullable). "
            "Normalize dates to YYYY-MM-DD. Do not invent facts unsupported by the text."
        )
        data, in_tok, out_tok, calls = client.generate_json(
            sys_prompt, f"Document Title: {doc_title}\n\nText:\n{text[:6000]}"
        )
        if isinstance(data, list) and data:
            validated: List[ExtractedClaimSchema] = []
            year = reference_year or datetime.now(timezone.utc).year
            for item in data:
                try:
                    c = ExtractedClaimSchema.model_validate(item)
                    c.source_document_id = document_id
                    c.normalized_value = normalize_value(c.value, year)
                    # Cap LLM self-reported confidence to avoid blind trust
                    c.confidence = min(0.92, c.confidence)
                    validated.append(c)
                except Exception:
                    continue
            if validated:
                return validated, in_tok, out_tok, calls

    det_claims = extract_claims_deterministic(
        text=text,
        doc_title=doc_title,
        document_id=document_id,
        pages=pages,
        reference_year=reference_year,
    )
    return det_claims, 0, 0, 0
