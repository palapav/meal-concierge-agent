import os
from typing import Optional
from dotenv import load_dotenv
from logger import log_event

# Load environment variables from .env file if available
load_dotenv()

class SecretManagerService:
    """Secure Secret Management Service supporting environment variables, .env, and local fallback."""

    def __init__(self):
        self._cache = {}

    def get_secret(self, secret_key: str, default_value: Optional[str] = None) -> Optional[str]:
        """Retrieves secret securely with caching and log masking."""
        if secret_key in self._cache:
            return self._cache[secret_key]

        val = os.environ.get(secret_key)
        if not val:
            val = default_value

        if val:
            masked = val[:3] + "..." + val[-3:] if len(val) > 6 else "***"
            log_event("SECRET_LOADED", payload={"secret_key": secret_key, "masked_val": masked})
            self._cache[secret_key] = val
        else:
            log_event("SECRET_NOT_FOUND", payload={"secret_key": secret_key})

        return val

secret_manager = SecretManagerService()
