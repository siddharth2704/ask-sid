import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # Qdrant: use QDRANT_URL (+ key) for Qdrant Cloud, else an in-process local folder.
    qdrant_url: str | None = os.environ.get("QDRANT_URL")
    qdrant_api_key: str | None = os.environ.get("QDRANT_API_KEY")
    qdrant_path: str = os.environ.get("QDRANT_PATH", ".qdrant_local")
    collection: str = os.environ.get("QDRANT_COLLECTION", "public")
    # Dense embeddings come from a hosted OpenAI-compatible API: a local model did not fit
    # in Render free-tier RAM (512 MB). Defaults target the Gemini embeddings endpoint.
    embed_base_url: str = os.environ.get(
        "EMBED_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"
    )
    embed_api_key: str = os.environ.get("EMBED_API_KEY", "")
    embed_model: str = os.environ.get("EMBED_MODEL", "gemini-embedding-001")
    embed_dim: int = int(os.environ.get("EMBED_DIM", "768"))
    # One OpenAI-compatible interface: switching Groq/Gemini/vLLM is an env change.
    llm_base_url: str = os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    llm_api_key: str = os.environ.get("LLM_API_KEY", "")
    llm_model: str = os.environ.get("LLM_MODEL", "openai/gpt-oss-120b")
    # Minimum dense cosine similarity of the best chunk; below it the question is treated as
    # off-topic and answered with a refusal without calling the LLM. Calibrated on the real
    # corpus: answerable questions score >= 0.59, clearly off-topic ones ~0.44.
    min_relevance: float = float(os.environ.get("MIN_RELEVANCE", "0.55"))
    contact_email: str = os.environ.get("CONTACT_EMAIL", "the owner via their GitHub profile")


def get_settings() -> Settings:
    return Settings()
