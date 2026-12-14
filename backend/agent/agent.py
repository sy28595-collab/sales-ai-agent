
import os
from dotenv import load_dotenv
from google import genai

from .prompts import SYSTEM_PROMPT

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env")

client = genai.Client(api_key=API_KEY)

MODEL_NAME = "gemini-3.5-flash-lite"


def get_ai_response(message, history=None):

    if history is None:
        history = []

    conversation = []

    for item in history:
        conversation.append({
            "role": item["role"],
            "content": item["content"]
        })

    conversation.append({
        "role": "user",
        "content": message
    })

    try:
        interaction = client.interactions.create(
            model=MODEL_NAME,
            input=conversation,
            system_instruction=SYSTEM_PROMPT
        )

        return interaction.output_text

    except Exception as error:
        print("Gemini Error:", error)
        return "Sorry, I am unable to respond right now."
