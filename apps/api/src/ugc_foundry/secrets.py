import os

import keyring

SERVICE_NAME = "ugc-foundry-os"


class SecretStore:
    """Keeps provider credentials in the host OS keychain with environment fallback."""

    ENV_NAMES = {
        "openai": "OPENAI_API_KEY",
        "fastrouter": "FASTROUTER_API_KEY",
    }

    def set(self, provider: str, value: str) -> str:
        keyring.set_password(SERVICE_NAME, provider, value)
        return f"keychain://{SERVICE_NAME}/{provider}"

    def get(self, provider: str) -> str | None:
        env_name = self.ENV_NAMES.get(provider)
        if env_name and os.getenv(env_name):
            return os.environ[env_name]
        try:
            return keyring.get_password(SERVICE_NAME, provider)
        except keyring.errors.KeyringError:
            return None

    def delete(self, provider: str) -> None:
        try:
            keyring.delete_password(SERVICE_NAME, provider)
        except keyring.errors.PasswordDeleteError:
            pass
