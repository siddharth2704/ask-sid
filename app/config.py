import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # Qdrant: use QDRANT_URL (+ key) for Qdrant Cloud, else an in-process local folder.
    qdrant_url: str | None = os.environ.get("QDRANT_URL")
    qdrant_api_key: str | None = os.environ.get("QDRANT_API_KEY")
    qdrant_path: str = os.environ.get("QDRANT_PATH", ".qdrant_local")
    collection: str = os.environ.get("QDRANT_COLLECTION", "public")
    embed_model: str = os.environ.get("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
    # One OpenAI-compatible interface: switching Groq/Gemini/vLLM is an env change.
    llm_base_url: str = os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    llm_api_key: str = os.environ.get("LLM_API_KEY", "")
    llm_model: str = os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile")
    contact_email: str = os.environ.get("CONTACT_EMAIL", "the owner via their GitHub profile")


def get_settings() -> Settings:
    return Settings()
