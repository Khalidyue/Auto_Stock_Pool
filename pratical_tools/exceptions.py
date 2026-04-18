"""Project-specific exceptions."""


class PracticalToolsError(Exception):
    """Base exception for the lightweight personal tool."""


class ConfigurationError(PracticalToolsError):
    """Raised when configuration is missing or invalid."""


class DependencyMissingError(PracticalToolsError):
    """Raised when an optional dependency is required but unavailable."""


class DataAccessError(PracticalToolsError):
    """Raised when data cannot be loaded or normalized safely."""


class PermissionDeniedError(DataAccessError):
    """Raised when a real data source rejects the request or token."""
