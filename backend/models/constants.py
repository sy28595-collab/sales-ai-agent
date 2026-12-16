"""
Shared value lists stored in the database.
"""

LEAD_SOURCES = ["website_form", "chat", "manual"]
LEAD_CATEGORIES = ["Hot", "Warm", "Nurture", "Disqualified"]
LEAD_STATUSES = ["new", "in_progress", "qualified", "disqualified", "converted", "closed"]
PIPELINE_STAGES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]
DISQUALIFIED_PIPELINE_STAGE = "lost"
MESSAGE_ROLES = ["user", "assistant", "system"]
CONVERSATION_STATUSES = ["active", "human_requested", "closed", "abandoned"]
NOTIFICATION_TYPES = ["high_priority_lead", "human_assistance", "lead_assigned", "general"]
