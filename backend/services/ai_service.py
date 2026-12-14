
import time
from backend.agent.gemini_service import GeminiService


class AIService:

    def __init__(self):
        self.gemini = GeminiService()

    def generate_response(self, message, history=None):

        if not message or not message.strip():
            raise ValueError("Message cannot be empty.")

        for attempt in range(3):
            try:
                response = self.gemini.generate_response(
                    message=message,
                    history=history
                )

                if not response or response.startswith("Sorry,"):
                    raise RuntimeError(response or "Empty Gemini response")

                return response

            except Exception as error:
                print(f"AI Service Error (attempt {attempt + 1}): {error}")

                if attempt == 2:
                    raise RuntimeError(
                        "AI service is temporarily unavailable. Please try again."
                    ) from error

                time.sleep(2 ** attempt)
