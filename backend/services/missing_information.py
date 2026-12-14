FIELDS_TO_COLLECT = (
    "name",
    "email",
    "phone",
    "company",
    "business_type",
    "requirement",
    "budget",
    "timeline",
    "urgency",
    "purchase_intent",
    "decision_role",
)


def detect_missing_information(lead: dict) -> dict:
    """Report absent lead details without treating optional fields as invalid."""
    missing_fields = [
        field
        for field in FIELDS_TO_COLLECT
        if lead.get(field) is None or str(lead.get(field)).strip() == ""
    ]
    return {
        "missing_fields": missing_fields,
        "total_missing": len(missing_fields),
        "complete": not missing_fields,
    }
