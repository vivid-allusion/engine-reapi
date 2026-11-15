"""Identity constants. Standard library only.

The TUI imports this module, not ``engine.py``, so reading the provider's
display name never pulls in the provider's SDK.
"""

PROVIDER_NAME = "reAPI"
PROVIDER_HOMEPAGE = "https://reapi.ai"
PLATFORM = "reapi"
API_KEY_ENV_VAR = "REAPI_API_KEY"
API_KEY_PATTERN = r".+"
