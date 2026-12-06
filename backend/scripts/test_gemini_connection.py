"""Make one live Gemini request to validate backend credentials and model access."""

import sys

from app.core.config import get_settings
from app.modules.diagnostics.gemini_adapter import GeminiAdapter
from app.modules.diagnostics.openai_adapter import AIUnavailable


def main() -> int:
    settings = get_settings()
    if settings.ai_provider.lower() != "gemini":
        print("Set AI_PROVIDER=gemini in backend/.env before this check.", file=sys.stderr)
        return 2
    try:
        result = GeminiAdapter(settings).respond(
            "أجب باختصار واشرح أن الاتصال يعمل.",
            {"latestMetric": None, "recentEvents": [], "recentFindings": [], "conversationHistory": []},
        )
    except AIUnavailable as exc:
        print(f"Gemini connectivity check failed: {exc}", file=sys.stderr)
        return 1
    if not result.get("content"):
        print("Gemini connectivity check failed: empty model response.", file=sys.stderr)
        return 1
    print(f"Gemini connectivity check passed (model: {settings.gemini_model}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
