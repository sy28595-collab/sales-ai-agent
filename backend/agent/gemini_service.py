
import os
from dotenv import load_dotenv
from google import genai

from .prompts import SYSTEM_PROMPT

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

MODEL_NAME ="gemini-3.5-flash-lite"


class GeminiService:

    def __init__(self):
        if not API_KEY:
            raise ValueError("GEMINI_API_KEY not found in .env")

        self.client = genai.Client(api_key=API_KEY)

    def generate_response(self, message, history=None):

        if history is None:
            history = []

        conversation = []

        for item in history:
            conversation.append({
                "role": item["role"],
                "parts": [{"text": item["content"]}]
            })

        conversation.append({
            "role": "user",
            "parts": [{"text": message}]
        })

        try:
            response = self.client.models.generate_content(
                model=MODEL_NAME,
                contents=conversation,
                config={
                    "system_instruction": SYSTEM_PROMPT
                }
            )

            return response.text

        except Exception as error:
            print("Gemini Error:", error)
            return "Sorry, I am unable to respond right now."
