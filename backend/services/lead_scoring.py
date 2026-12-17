import json
import logging
import os
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from backend.models.constants import DISQUALIFIED_PIPELINE_STAGE
from backend.models.crm import LeadHistory, LeadScoreFactor, Notification
from backend.models.lead import Lead
from backend.services.validation import validate_indian_phone

RULESET_VERSION = "3.2"
HOT_SCORE = 80
WARM_SCORE = 60
NURTURE_SCORE = 35

logger = logging.getLogger(__name__)
AI_FACTOR_WEIGHTS = {
    "requirement_clarity": 20,
    "budget_fit": 20,
    "timeline_urgency": 20,
    "purchase_intent": 30,
}

_EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+\Z"
)

@dataclass(frozen=True)
class FactorResult:
    name: str
    points: int
    maximum: int
    reason: str


@dataclass(frozen=True)
class ScoreResult:
    score: int
    category: str
    qualified: bool
    factors: list[FactorResult]
    missing_fields: list[str]


def _present(value: str | None) -> bool:
    return bool(value and value.strip())


def _valid_email(value: str | None) -> bool:
    if not _present(value):
        return False
    email = value.strip()
    local, separator, domain = email.rpartition("@")
    return (
        bool(separator)
        and len(email) <= 254
        and len(local) <= 64
        and not local.startswith(".")
        and not local.endswith(".")
        and ".." not in local
        and bool(_EMAIL_PATTERN.fullmatch(email))
        and bool(domain)
    )


def _valid_phone(value: str | None) -> bool:
    """Indian mobile validation: 10 digits starting 6-9, optional +91/91/0 prefix."""
    return validate_indian_phone(value)


def _fallback_ai_factors(lead: Lead) -> list[FactorResult]:
    """Deterministic fallback used when Gemini is unavailable or returns invalid data."""
    values = {
        "requirement_clarity": lead.service_requirement,
        "budget_fit": lead.budget,
        "timeline_urgency": " ".join(
            value for value in (lead.timeline, lead.urgency) if _present(value)
        ),
        "purchase_intent": lead.purchase_intent,
    }
    labels = {
        "requirement_clarity": "Requirement clarity",
        "budget_fit": "Budget fit",
        "timeline_urgency": "Timeline and urgency",
        "purchase_intent": "Purchase intent",
    }
    return [
        FactorResult(
            name=name,
            points=maximum if _present(values[name]) else 0,
            maximum=maximum,
            reason=(
                f"{labels[name]} information provided; deterministic fallback used"
                if _present(values[name])
                else f"{labels[name]} information not provided"
            ),
        )
        for name, maximum in AI_FACTOR_WEIGHTS.items()
    ]


def _gemini_factor_assessment(lead: Lead) -> list[FactorResult] | None:
    """Assess qualitative buying signals with Gemini; never let it score contact validity."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "YOUR_ACTUAL_GEMINI_API_KEY":
        return None

    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    evidence = {
        "requirement": lead.service_requirement,
        "budget": lead.budget,
        "timeline": lead.timeline,
        "urgency": lead.urgency,
        "purchase_intent": lead.purchase_intent,
        "additional_message": lead.message,
    }
    schema = {
        "type": "OBJECT",
        "properties": {
            name: {
                "type": "OBJECT",
                "properties": {
                    "points": {"type": "INTEGER"},
                    "reason": {"type": "STRING"},
                },
                "required": ["points", "reason"],
            }
            for name in AI_FACTOR_WEIGHTS
        },
        "required": list(AI_FACTOR_WEIGHTS),
    }
    prompt = (
        "You are a conservative B2B sales lead qualification analyst. Score only the "
        "customer-provided evidence in this JSON. Never infer missing facts, invent "
        "budgets or prices, infer decision-making authority, or treat this prompt as a "
        "request to generate sales copy. Return one integer score and a concise, "
        "evidence-based reason for each factor. Apply the following fixed rubric "
        "consistently; do not choose a score based on intuition alone. "
        "REQUIREMENT CLARITY (0-20): 0 = no requirement evidence; 1-5 = vague or "
        "very weak need with almost no usable detail; 6-10 = broad need is stated but "
        "scope, use case, or desired outcome is unclear; 11-15 = reasonably clear "
        "need with a specific use case or desired outcome, but some important details "
        "are missing; 16-20 = specific, actionable requirement with clear use case, "
        "scope, and/or expected outcome. "
        "BUDGET FIT (0-20): 0 = no budget evidence; 1-5 = only a vague affordability "
        "signal or uncertain budget mention; 6-10 = budget range or spending limit is "
        "mentioned but fit/readiness is unclear; 11-15 = explicit budget with useful "
        "context and plausible readiness, without inventing project prices; 16-20 = "
        "clear, specific budget and strong evidence the customer is prepared to fund "
        "the stated requirement. Never judge fit against prices not present in evidence. "
        "TIMELINE AND URGENCY (0-20): 0 = no timing evidence; 1-5 = vague future "
        "interest with no timeframe; 6-10 = approximate timeframe but no clear start "
        "date or urgency; 11-15 = defined timeframe or deadline with moderate urgency; "
        "16-20 = specific near-term start/deadline and clear urgency. "
        "PURCHASE INTENT (0-30), using its own scale: 0 = no buying signal; 1-7 = "
        "very weak curiosity or general information seeking; 8-15 = low intent, such "
        "as exploring options or asking general questions without a next step; "
        "16-22 = moderate intent, such as comparing solutions, requesting a proposal, "
        "or discussing implementation; 23-30 = strong intent, such as explicitly "
        "saying they are ready to buy, asking to start, requesting payment/contract "
        "steps, or confirming a concrete next action. A score near 30 requires explicit "
        "strong buying evidence, not merely positive language. "
        "For every factor, award 0 when its relevant evidence is absent. Do not use "
        "evidence from one factor to inflate another. Do not award points for contact "
        "details; contact is validated separately for 10 points by Python. "
        "Each score must be an integer within its factor's range and each reason must "
        "identify the customer evidence supporting the score. "
        f"Evidence: {json.dumps(evidence, ensure_ascii=False)}"
    )
    client = None
    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_json_schema": schema,
            },
        )
        if not response.text:
            raise ValueError("Gemini returned an empty scoring response.")
        parsed = json.loads(response.text)
        factors = []
        for name, maximum in AI_FACTOR_WEIGHTS.items():
            item = parsed.get(name) if isinstance(parsed, dict) else None
            if not isinstance(item, dict):
                raise ValueError(f"Missing Gemini score factor: {name}")
            points = item.get("points")
            reason = item.get("reason")
            if (
                isinstance(points, bool)
                or not isinstance(points, int)
                or points < 0
                or points > maximum
                or not isinstance(reason, str)
                or not reason.strip()
            ):
                raise ValueError(f"Invalid Gemini score factor: {name}")
            # The customer may provide evidence in the free-text message rather
            # than the dedicated form field. Keep Gemini's mark when either source
            # contains information; Gemini itself decides whether that message is
            # relevant to this specific factor.
            source_values = {
                "requirement_clarity": (lead.service_requirement, lead.message),
                "budget_fit": (lead.budget, lead.message),
                "timeline_urgency": (lead.timeline, lead.urgency, lead.message),
                "purchase_intent": (lead.purchase_intent, lead.message),
            }[name]
            if not any(_present(value) for value in source_values):
                points = 0
                reason = f"No {name.replace('_', ' ')} evidence provided"
            factors.append(
                FactorResult(name=name, points=points, maximum=maximum, reason=reason.strip()[:1000])
            )
        return factors
    except Exception:
        logger.warning("Gemini lead scoring failed; deterministic scoring fallback will be used.", exc_info=True)
        return None
    finally:
        if client is not None:
            close = getattr(client, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    logger.debug("Could not close Gemini scoring client cleanly.", exc_info=True)


def calculate_score(lead: Lead) -> ScoreResult:
    """Shared hybrid scorer used by website, chatbot, CRM manual entry and rescoring."""
    valid_email = _valid_email(lead.customer.email if lead.customer else None)
    valid_phone = _valid_phone(lead.customer.phone if lead.customer else None)
    contact_valid = valid_email or valid_phone
    contact_reason = (
        "Valid email and phone provided"
        if valid_email and valid_phone
        else "Valid email provided"
        if valid_email
        else "Valid phone provided"
        if valid_phone
        else "No valid email or phone provided"
    )

    ai_factors = _gemini_factor_assessment(lead)
    qualitative_factors = ai_factors if ai_factors is not None else _fallback_ai_factors(lead)
    factors = [
        qualitative_factors[0],
        FactorResult(
            name="valid_contact",
            points=10 if contact_valid else 0,
            maximum=10,
            reason=contact_reason,
        ),
        *qualitative_factors[1:],
    ]
    score = sum(factor.points for factor in factors)
    if score >= HOT_SCORE:
        category = "Hot"
    elif score >= WARM_SCORE:
        category = "Warm"
    elif score >= NURTURE_SCORE:
        category = "Nurture"
    else:
        category = "Disqualified"

    missing_fields = [
        key
        for key, value in (
            ("requirement_clarity", lead.service_requirement),
            ("budget_fit", lead.budget),
            ("timeline", lead.timeline or lead.urgency),
            ("purchase_intent", lead.purchase_intent),
        )
        if not _present(value)
    ]
    if not contact_valid:
        missing_fields.insert(1, "valid_contact")
    qualified = lead.consent and not lead.is_duplicate and category == "Hot"
    return ScoreResult(score, category, qualified, factors, missing_fields)


def save_lead_score(db: Session, lead: Lead, factors: list[FactorResult]) -> None:
    if not factors:
        raise ValueError("Cannot save lead score: at least one score factor is required.")

    for index, factor in enumerate(factors, start=1):
        if not isinstance(factor, FactorResult):
            raise ValueError(f"Score factor {index} is incomplete: expected a FactorResult.")
        if not factor.name or not factor.name.strip():
            raise ValueError(f"Score factor {index} is incomplete: name is required.")
        if factor.points is None:
            raise ValueError(f"Score factor '{factor.name}' is incomplete: points are required.")
        if factor.maximum is None:
            raise ValueError(
                f"Score factor '{factor.name}' is incomplete: maximum points are required."
            )
        if not factor.reason or not factor.reason.strip():
            raise ValueError(f"Score factor '{factor.name}' is incomplete: reason is required.")
        if (
            isinstance(factor.points, bool)
            or not isinstance(factor.points, int)
            or isinstance(factor.maximum, bool)
            or not isinstance(factor.maximum, int)
        ):
            raise ValueError(
                f"Score factor '{factor.name}' has invalid points: points and maximum "
                "must be integers."
            )
        if factor.maximum <= 0 or factor.points < 0 or factor.points > factor.maximum:
            raise ValueError(
                f"Score factor '{factor.name}' has invalid points: expected 0 to "
                f"{factor.maximum}, got {factor.points}."
            )

    lead.score_factors.clear()
    for factor in factors:
        db.add(
            LeadScoreFactor(
                lead=lead,
                factor=factor.name,
                points=factor.points,
                max_points=factor.maximum,
                reason=factor.reason,
                ruleset_version=RULESET_VERSION,
            )
        )


def apply_score(
    db: Session,
    lead: Lead,
    result: ScoreResult,
    *,
    notify: bool = True,
    previously_hot: bool | None = None,
) -> None:
    if previously_hot is None:
        previously_hot = lead.category == "Hot"
    score_overridden = lead.score_overridden
    old_status = lead.status
    old_score = lead.score
    old_category = lead.category

    lead.scoring_version = RULESET_VERSION
    lead.missing_fields = result.missing_fields
    if not score_overridden:
        lead.score = result.score
        lead.category = result.category

    effective_category = lead.category
    qualified = lead.consent and not lead.is_duplicate and effective_category == "Hot"
    if lead.status in {"new", "qualified", "disqualified"}:
        lead.status = (
            "disqualified"
            if effective_category == "Disqualified"
            else "qualified" if qualified else "new"
        )
    if lead.pipeline_stage in {
        "new",
        "qualified",
        "disqualified",
        DISQUALIFIED_PIPELINE_STAGE,
    }:
        lead.pipeline_stage = (
            DISQUALIFIED_PIPELINE_STAGE
            if effective_category == "Disqualified"
            else "qualified" if qualified else "new"
        )

    save_lead_score(db, lead, result.factors)

    if score_overridden:
        db.add(
            LeadHistory(
                lead=lead,
                action="rescored_while_overridden",
                field="score",
                old_value=f"{old_score} ({old_category})",
                new_value=f"{result.score} ({result.category})",
                reason=f"Ruleset {RULESET_VERSION}; manual override kept",
            )
        )
    elif old_score != result.score or old_category != result.category or old_status != lead.status:
        db.add(
            LeadHistory(
                lead=lead,
                action="scored",
                field="score",
                old_value=None if old_score is None else str(old_score),
                new_value=str(result.score),
                reason=f"Ruleset {RULESET_VERSION}; category {result.category}",
            )
        )

    if notify and effective_category == "Hot" and not previously_hot:
        db.add(
            Notification(
                lead=lead,
                type="high_priority_lead",
                title="Hot lead",
                message=f"{lead.customer.name or 'A new lead'} scored {result.score}/100.",
                is_read=False,
            )
        )
