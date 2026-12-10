from __future__ import annotations

from ..config import Settings
from .base import Provider, ProviderNotConfigured


def build_provider(settings: Settings) -> Provider:
    """Add new providers here; nothing else in the app changes."""
    if settings.ai_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise ProviderNotConfigured("ANTHROPIC_API_KEY is not set")
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(settings.anthropic_api_key, settings.anthropic_model)
    raise ProviderNotConfigured(f"Unknown AI_PROVIDER '{settings.ai_provider}'")
