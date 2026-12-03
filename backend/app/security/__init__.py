"""Checks on what people send and on what leaves the server."""


class SafetyUnavailable(Exception):
    """A safety check could not run. The request is refused."""
