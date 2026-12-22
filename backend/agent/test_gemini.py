
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
load_dotenv(PROJECT_ROOT / ".env")
if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
    load_dotenv(BACKEND_DIR / ".env")

api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
model_name = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

if not api_key:
    raise ValueError("GEMINI_API_KEY missing from .env")

llm = ChatGoogleGenerativeAI(
    model=model_name,
    max_retries=3,
)

try:
    response = llm.invoke(
        "You are Ordexa, an AI food ordering assistant. "
        "Introduce yourself in two short sentences."
    )

    print("Gemini connection successful!")
    print("Model:", model_name)
    print("Response:", response.content)

except Exception as error:
    print("Gemini request failed:")
    message = str(error)
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        secret = os.getenv(name)
        if secret:
            message = message.replace(secret, "[REDACTED]")
    message = re.sub(r"(?i)([?&]key=)[^&\s]+", r"\1[REDACTED]", message)
    message = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", message)
    print(type(error).__name__, message[:500])
