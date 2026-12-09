def detect_missing_information(lead):

    required_fields = [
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

    missing_information = []

    for field in required_fields:

        value = lead.get(field)

        if value is None or str(value).strip() == "":
            missing_information.append(field)

    return {
        "missing_fields": missing_information,
        "total_missing": len(missing_information),
        "complete": len(missing_information) == 0
    }


# TESTING
if __name__ == "__main__":

    sample_lead = {
        "name": "Rahul Sharma",
        "email": "rahul@gmail.com",
        "phone": "9876543210",
        "company": "ABC Technologies",
        "business_type": "Technology",
        "requirement": "AI Chatbot",
        "budget": None,
        "timeline": "30 days",
        "urgency": "High",
        "purchase_intent": "High",
        "decision_role": "Founder"
    }

    result = detect_missing_information(sample_lead)

    print("\nMISSING INFORMATION DETECTION")
    print("Missing Fields:", result["missing_fields"])
    print("Total Missing:", result["total_missing"])
    print("Lead Complete:", result["complete"])