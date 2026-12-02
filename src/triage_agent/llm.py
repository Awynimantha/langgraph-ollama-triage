from langchain_core.language_models import BaseChatModel
from langchain_groq import ChatGroq

from .config import Settings

REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 2


def get_llm(settings: Settings) -> BaseChatModel:
    """Build the chat model for the configured provider.

    Supported: "groq". "ollama" is reserved but not implemented yet.
    The Groq API key is read by ChatGroq from GROQ_API_KEY in the environment.
    """
    if settings.llm_provider == "groq":
        return ChatGroq(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )
    if settings.llm_provider == "ollama":
        raise NotImplementedError(
            "Ollama provider is not implemented yet (langchain-ollama is not installed)"
        )
    raise ValueError(f"unsupported LLM provider: '{settings.llm_provider}'")
