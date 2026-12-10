"""Safe, opt-in provider configuration discovery.

This module never returns credentials and never makes external API calls.
Only providers with a wired generation adapter are advertised.
"""
import os


PROVIDER_ENV = {
    "fal": "FAL_KEY",
}

CAPABILITIES = {
    "image": ("fal",),
    "video": ("fal",),
    "voice": ("fal",),
    "music": ("fal",),
}


def provider_status():
    provider_switch_enabled = os.getenv("NEXORA_ENABLE_EXTERNAL_PROVIDERS", "false").strip().lower() in {
        "1", "true", "yes", "on"
    }
    paid_generation_allowed = os.getenv("NEXORA_ALLOW_PAID_GENERATION", "false").strip().lower() in {
        "1", "true", "yes", "on"
    }
    enabled = provider_switch_enabled and paid_generation_allowed
    result = {
        "external_generation_enabled": enabled,
        "capabilities": {},
        "security": {
            "credentials_returned": False,
            "automatic_paid_requests": False,
            "provider_switch_enabled": provider_switch_enabled,
            "paid_generation_allowed": paid_generation_allowed,
            "per_request_confirmation_required": True,
        },
    }

    for capability, supported in CAPABILITIES.items():
        selected = os.getenv(
            f"NEXORA_{capability.upper()}_PROVIDER", ""
        ).strip().lower()
        if selected and selected not in supported:
            result["capabilities"][capability] = {
                "status": "invalid_provider",
                "provider": None,
                "supported": list(supported),
            }
            continue

        provider = selected or next(
            (name for name in supported if os.getenv(PROVIDER_ENV[name])),
            None,
        )
        key_present = bool(provider and os.getenv(PROVIDER_ENV[provider]))
        if not enabled:
            status = "disabled"
        elif not provider:
            status = "provider_not_selected"
        elif not key_present:
            status = "credential_missing"
        else:
            status = "configured_not_tested"

        result["capabilities"][capability] = {
            "status": status,
            "provider": provider,
            "supported": list(supported),
        }

    return result
