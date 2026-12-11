"""
Shared value lists stored in the database.

These are plain strings in SQLite. lead_management.py checks values against
these lists before saving, so every module uses the same spelling.
"""

# Where the lead came from
LEAD_SOURCES = ["website_form", "chat", "manual"]

# Lead categories produced by the scoring module (Kamlesh)
LEAD_CATEGORIES = ["Hot", "Warm", "Nurture", "Disqualified"]

# Overall lead status shown in the CRM
LEAD_STATUSES = ["new", "in_progress", "qualified", "disqualified", "converted", "closed"]

# Sales pipeline stages shown in the CRM (Pooja)
PIPELINE_STAGES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]
DISQUALIFIED_PIPELINE_STAGE = "lost"

# Conversation message roles (Papiya's chatbot)
MESSAGE_ROLES = ["user", "assistant", "system"]

# Conversation states
CONVERSATION_STATUSES = ["active", "human_requested", "closed"]

# Notification types (Kamlesh's notification module)
NOTIFICATION_TYPES = ["high_priority_lead", "human_assistance", "lead_assigned", "general"]
