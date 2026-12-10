import os
import json
import time

from dotenv import load_dotenv

from backend.services.validation import validate_lead
from backend.services.missing_information import detect_missing_information


load_dotenv()


class GeminiConfigurationError(Exception):
    """Raised when Gemini API configuration is missing."""


class LeadExtractionError(Exception):
    """Raised when Gemini extraction fails."""


def get_gemini_client():
    """
    Initialize Gemini client only when extraction is requested.
    Application startup will not fail if API key is missing.
    """

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY is missing. Please configure it in your .env file."
        )

    from google import genai

    return genai.Client(api_key=api_key)


def extract_lead(conversation):

    # Validate conversation
    if not conversation or not conversation.strip():
        raise ValueError("Conversation cannot be empty.")

    prompt = f"""
    You are an AI Lead Extraction Assistant.

    Extract the following information from the customer conversation:

    name, email, phone, company, business_type,
    requirement, budget, timeline, urgency,
    purchase_intent, decision_role.

    Rules:
    - Never invent information.
    - Return null when information is missing.
    - Urgency must be High or Normal.
    - Purchase intent must be High, Medium or Low.
    - Return JSON only.

    Customer Conversation:
    {conversation}
    """

    schema = {
        "type": "OBJECT",
        "properties": {
            "name": {"type": "STRING", "nullable": True},
            "email": {"type": "STRING", "nullable": True},
            "phone": {"type": "STRING", "nullable": True},
            "company": {"type": "STRING", "nullable": True},
            "business_type": {"type": "STRING", "nullable": True},
            "requirement": {"type": "STRING", "nullable": True},
            "budget": {"type": "STRING", "nullable": True},
            "timeline": {"type": "STRING", "nullable": True},
            "urgency": {"type": "STRING", "nullable": True},
            "purchase_intent": {"type": "STRING", "nullable": True},
            "decision_role": {"type": "STRING", "nullable": True}
        },
        "required": [
            "name", "email", "phone", "company",
            "business_type", "requirement", "budget",
            "timeline", "urgency", "purchase_intent",
            "decision_role"
        ]
    }

    # Lazy Gemini initialization
    client = get_gemini_client()

    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    lead = None

    # Gemini API with retry handling
    for attempt in range(3):

        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_json_schema": schema
                }
            )

            if not response.text:
                raise LeadExtractionError(
                    "Gemini returned an empty response."
                )

            lead = json.loads(response.text)

            if not isinstance(lead, dict):
                raise LeadExtractionError(
                    "Gemini returned an invalid JSON structure."
                )

            break

        except json.JSONDecodeError as error:
            raise LeadExtractionError(
                "Gemini returned invalid JSON."
            ) from error

        except LeadExtractionError:
            raise

        except Exception as error:

            error_message = str(error)

            temporary_error = any(
                code in error_message
                for code in ["503", "429", "500", "502", "504", "timeout"]
            )

            if temporary_error and attempt < 2:
                time.sleep(2)
                continue

            raise LeadExtractionError(
                f"Gemini extraction failed: {error}"
            ) from error

    if lead is None:
        raise LeadExtractionError("Lead extraction could not be completed.")

    # Ensure all expected fields exist
    expected_fields = [
        "name", "email", "phone", "company",
        "business_type", "requirement", "budget",
        "timeline", "urgency", "purchase_intent",
        "decision_role"
    ]

    for field in expected_fields:
        lead.setdefault(field, None)

    # Validate extracted information
    errors = validate_lead(lead)

    # Detect missing information
    missing_info = detect_missing_information(lead)

    if errors:
        status = "Validation Failed"
    else:
        status = "Valid New Lead"

    return {
        "lead": lead,
        "validation_errors": errors,
        "missing_information": missing_info,
        "status": status
    }