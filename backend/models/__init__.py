"""
ORM models. Import from here: `from backend.models import Lead, Customer`.
"""

from backend.models.conversation import Conversation, Message
from backend.models.crm import Assignment, LeadHistory, LeadScoreFactor, Note, Notification
from backend.models.customer import Customer
from backend.models.lead import Lead

__all__ = [
    "Assignment",
    "Conversation",
    "Customer",
    "Lead",
    "LeadHistory",
    "LeadScoreFactor",
    "Message",
    "Note",
    "Notification",
]
