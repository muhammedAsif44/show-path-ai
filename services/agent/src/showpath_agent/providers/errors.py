"""Shared error for providers that cannot start because a setting or key is missing."""


class ProviderConfigError(Exception):
    """A provider is chosen in settings but not configured. The message says what to set."""
