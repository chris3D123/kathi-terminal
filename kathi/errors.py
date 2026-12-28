class KathiError(Exception):
    """A problem the user can understand. Shown as one line, no traceback."""


class UsageError(KathiError):
    """Wrong arguments. The terminal prints the command's usage line."""


class NotFound(KathiError):
    """A service answered that it has nothing on the thing you asked about."""
