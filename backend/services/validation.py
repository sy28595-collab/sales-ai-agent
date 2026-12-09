import re


# 1. Email Validation
def validate_email(email):

    if not email:
        return False

    pattern = r"^[\w.-]+@[\w.-]+\.\w+$"

    return bool(re.match(pattern, email))


# 2. Phone Validation (Indian mobile number)
def validate_phone(phone):

    if not phone:
        return False

    pattern = r"^[6-9]\d{9}$"

    return bool(re.match(pattern, phone))


# 3. Lead Validation
def validate_lead(lead):

    errors = []

    # Required information
    required_fields = [
        "name",
        "email",
        "phone",
        "company",
        "business_type",
        "requirement",
        "budget",
        "timeline",
        "decision_role"
    ]

    # Check missing information
    for field in required_fields:

        if not lead.get(field):
            errors.append(f"{field} is missing")

    # Validate email
    if lead.get("email") and not validate_email(lead["email"]):
        errors.append("Invalid email address")

    # Validate phone
    if lead.get("phone") and not validate_phone(lead["phone"]):
        errors.append("Invalid phone number")

    return errors


# 4. Testing
if __name__ == "__main__":

    lead = {
        "name": "Rahul Sharma",
        "email": "rahul@gmail.com",
        "phone": "9876543210",
        "company": "ABC Technologies",
        "business_type": "technology",
        "requirement": "AI chatbot",
        "budget": "50000",
        "timeline": "within 30 days",
        "decision_role": "founder"
    }

    errors = validate_lead(lead)

    if errors:

        print("VALIDATION FAILED")

        for error in errors:
            print("-", error)

    else:

        print("Lead Validation Successful!")