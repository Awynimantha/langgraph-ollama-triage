import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

SUPPORTED_PROVIDERS = ("groq", "ollama")


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_model: str
    llm_temperature: float
    ollama_base_url: str
    max_tool_calls: int


def load_settings() -> Settings:
    """Read settings from environment variables (and .env), applying defaults.

    The API key is intentionally not stored here: ChatGroq reads
    GROQ_API_KEY from the environment itself.
    """
    provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"LLM_PROVIDER must be one of {SUPPORTED_PROVIDERS}, got '{provider}'"
        )
    if provider == "groq" and not os.getenv("GROQ_API_KEY"):
        raise ValueError("GROQ_API_KEY is not set (add it to .env)")

    try:
        temperature = float(os.getenv("LLM_TEMPERATURE", "0"))
        max_tool_calls = int(os.getenv("MAX_TOOL_CALLS", "15"))
    except ValueError as e:
        raise ValueError(f"invalid number in settings: {e}") from e
    if max_tool_calls < 1:
        raise ValueError("MAX_TOOL_CALLS must be at least 1")

    return Settings(
        llm_provider=provider,
        llm_model=os.getenv("LLM_MODEL", "openai/gpt-oss-120b"),
        llm_temperature=temperature,
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        max_tool_calls=max_tool_calls,
    )
