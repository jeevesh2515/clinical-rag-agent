"""LLM module — provider abstractions and the model registry."""
from app.llm.providers import (
    LLM,
    AnthropicLLM,
    ChatMessage,
    CohereLLM,
    GeminiLLM,
    OpenAILLM,
    OpenRouterLLM,
    ProviderError,
    ProviderNotConfiguredError,
)
from app.llm.registry import (
    DEFAULT_MODEL_ID,
    MODELS,
    get_llm,
    get_spec,
    list_models_for_api,
)

__all__ = [
    "DEFAULT_MODEL_ID",
    "LLM",
    "MODELS",
    "AnthropicLLM",
    "ChatMessage",
    "CohereLLM",
    "GeminiLLM",
    "OpenAILLM",
    "OpenRouterLLM",
    "ProviderError",
    "ProviderNotConfiguredError",
    "get_llm",
    "get_spec",
    "list_models_for_api",
]
