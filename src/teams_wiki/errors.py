"""Errors the compile pipeline raises before it can write a result."""


class WikiError(Exception):
    """A compile failed before it could write a result."""
