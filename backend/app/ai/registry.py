from __future__ import annotations

from ..config import Settings
from .base import Provider, ProviderNotConfigured


def build_provider(settings: Settings) -> Provider:
    """Add new providers here; nothing else in the app changes. Ollama (local, free) is the default;
    Anthropic is an OPTIONAL integration that only activates when explicitly selected and a key is set."""
    if settings.ai_provider == "ollama":
        from .ollama_provider import OllamaProvider
        return OllamaProvider(settings.ollama_base_url, settings.ollama_model, num_ctx=settings.ollama_num_ctx,
                              keep_alive=settings.ollama_keep_alive, timeout_s=settings.ollama_timeout_s)
    if settings.ai_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise ProviderNotConfigured("ANTHROPIC_API_KEY is not set")
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(settings.anthropic_api_key, settings.anthropic_model)
    raise ProviderNotConfigured(f"Unknown AI_PROVIDER '{settings.ai_provider}'")
