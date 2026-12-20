"""Typed errors for the optimizer lab."""


class OptimizerError(Exception):
    """Base class for all lab errors."""


class ParseError(OptimizerError):
    """Raised when SQL cannot be parsed by the supported grammar."""


class CatalogError(OptimizerError):
    """Raised for unknown or duplicate catalog objects."""


class ValidationError(OptimizerError):
    """Raised when a query, catalog, or configuration is invalid."""

    def __init__(self, message, issues=None):
        super().__init__(message)
        self.issues = list(issues or [])


class ExecutionError(OptimizerError):
    """Raised when in-memory execution fails."""


class PersistenceError(OptimizerError):
    """Raised when saving or loading state fails."""
