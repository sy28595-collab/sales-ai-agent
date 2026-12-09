def check_duplicate(new_lead, existing_leads):

    new_email = (new_lead.get("email") or "").strip().lower()
    new_phone = (new_lead.get("phone") or "").strip()

    for lead in existing_leads:

        old_email = (lead.get("email") or "").strip().lower()
        old_phone = (lead.get("phone") or "").strip()

        if new_email and new_email == old_email:
            return {
                "duplicate": True,
                "reason": "Email already exists"
            }

        if new_phone and new_phone == old_phone:
            return {
                "duplicate": True,
                "reason": "Phone number already exists"
            }

    return {
        "duplicate": False,
        "reason": "New lead"
    }


# Testing
if __name__ == "__main__":

    existing_leads = [
        {
            "name": "Rahul Sharma",
            "email": "rahul@gmail.com",
            "phone": "9876543210"
        }
    ]

    new_lead = {
        "name": "Rahul Sharma",
        "email": "rahul@gmail.com",
        "phone": "9876543210"
    }

    result = check_duplicate(new_lead, existing_leads)

    print("Duplicate Detection Result:")
    print(result)