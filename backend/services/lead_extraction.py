import os
import json
import time

from google import genai
from dotenv import load_dotenv

from backend.services.validation import validate_lead
from backend.services.duplicate_detection import check_duplicate
from backend.services.missing_information import detect_missing_information


# Load API Key
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env file")

client = genai.Client(api_key=API_KEY)


def extract_lead(conversation, existing_leads=None):

    if existing_leads is None:
        existing_leads = []

    prompt = f"""
    You are an AI Lead Extraction Assistant.

    Extract the following information from the customer conversation:

    1. name
    2. email
    3. phone
    4. company
    5. business_type
    6. requirement
    7. budget
    8. timeline
    9. urgency
    10. purchase_intent
    11. decision_role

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
            "decision_role"
        ]
    }

    # Gemini Extraction with Retry
    for attempt in range(3):

        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_json_schema": schema
                }
            )

            if not response.text:
                raise ValueError("Empty response from Gemini")

            lead = json.loads(response.text)
            break

        except Exception as error:

            error_message = str(error)

            temporary_error = any(
                code in error_message
                for code in ["503", "429", "500", "502", "504"]
            )

            if temporary_error and attempt < 2:
                print("Gemini temporarily unavailable. Retrying...")
                time.sleep(3)

            else:
                raise RuntimeError(
                    f"Lead extraction failed: {error}"
                ) from error

    # Lead Validation
    errors = validate_lead(lead)

    # Missing Information Detection
    missing_info = detect_missing_information(lead)

    # Duplicate Detection
    if errors:

        duplicate_result = {
            "duplicate": False,
            "reason": "Duplicate check skipped because validation failed"
        }

        status = "Validation Failed"

    else:

        duplicate_result = check_duplicate(
            lead,
            existing_leads
        )

        if duplicate_result["duplicate"]:
            status = "Duplicate Lead"
        else:
            status = "Valid New Lead"

    # Final Result
    return {
        "lead": lead,
        "validation_errors": errors,
        "duplicate_check": duplicate_result,
        "missing_information": missing_info,
        "status": status
    }


# TESTING
if __name__ == "__main__":

    conversation = """
    My name is Rahul Sharma.
    My email is rahul@gmail.com.
    My phone number is 9876543210.
    I work at ABC Technologies.
    We are a technology business.
    I need an AI chatbot.
    Our budget is 50000.
    We need it within 30 days.
    I am the founder.
    """

    existing_leads = []

    try:

        print("\nAI LEAD EXTRACTION SYSTEM")

        result = extract_lead(
            conversation,
            existing_leads
        )

        print("\nEXTRACTED LEAD INFORMATION")

        for key, value in result["lead"].items():
            print(f"{key}: {value}")

        print("\nVALIDATION RESULT")

        if result["validation_errors"]:
            for error in result["validation_errors"]:
                print("-", error)
        else:
            print("Lead Validation Successful!")

        print("\nDUPLICATE DETECTION RESULT")
        print(result["duplicate_check"])

        print("\nMISSING INFORMATION RESULT")
        print(result["missing_information"])

        print("\nFINAL LEAD STATUS")
        print(result["status"])

    except Exception as error:
        print("\nERROR:", error)