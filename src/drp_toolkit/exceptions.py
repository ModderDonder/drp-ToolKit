"""Exception hierarchy for drp-Toolkit."""


class DRPError(Exception):
    """Base exception for DRP-related errors."""


class DRPFormatError(DRPError):
    """Raised when an archive does not match the supported DRP structure."""


class DRPBoundsError(DRPFormatError):
    """Raised when a parsed field or data range exceeds archive boundaries."""
