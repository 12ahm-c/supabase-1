"""Make one live Groq request to validate the configured key and model access."""

import sys

from app.core.config import get_settings
from app.modules.diagnostics.groq_adapter import GroqAdapter
from app.modules.diagnostics.openai_adapter import AIUnavailable


def main() -> int:
    settings = get_settings()
    if settings.ai_provider.lower() != "groq":
        print("Set AI_PROVIDER=groq in backend/.env before this check.", file=sys.stderr)
        return 2
    try:
        result = GroqAdapter(settings).respond(
            "أجب بإيجاز أن الاتصال يعمل.",
            {"latestMetric": None, "recentEvents": [], "recentFindings": [], "conversationHistory": []},
        )
    except AIUnavailable as exc:
        print(f"Groq connectivity check failed: {exc}", file=sys.stderr)
        return 1
    if not result.get("content"):
        print("Groq connectivity check failed: empty model response.", file=sys.stderr)
        return 1
    print(f"Groq connectivity check passed (model: {settings.groq_model}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
