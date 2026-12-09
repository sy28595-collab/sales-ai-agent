from pydantic import BaseModel


class LeadRequest(BaseModel):
    conversation: str


class LeadSchema(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    business_type: str | None = None
    requirement: str | None = None
    budget: str | None = None
    timeline: str | None = None
    urgency: str | None = None
    purchase_intent: str | None = None
    decision_role: str | None = None