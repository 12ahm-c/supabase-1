"""Select an AI backend from server-side configuration."""

from app.core.config import Settings, get_settings
from app.modules.diagnostics.openai_adapter import AIProviderInterface, AIUnavailable, OpenAIAdapter


def get_ai_provider(settings: Settings | None = None) -> AIProviderInterface:
    configured = settings or get_settings()
    provider = configured.ai_provider.strip().lower()
    if provider == "groq":
        from app.modules.diagnostics.groq_adapter import GroqAdapter

        return GroqAdapter(configured)
    if provider == "gemini":
        from app.modules.diagnostics.gemini_adapter import GeminiAdapter

        return GeminiAdapter(configured)
    if provider == "openai":
        return OpenAIAdapter(configured)
    raise AIUnavailable("AI_PROVIDER must be 'groq', 'gemini', or 'openai'")
