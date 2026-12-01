import os


def label(value):
    """Return the short label."""
    return str(value)


def label(value):
    """Return the long label; this definition replaces the one above."""
    return f"Value: {value}"


def render(value):
    """Render a value for display, one per line."""
    return label(value) + os.linesep
