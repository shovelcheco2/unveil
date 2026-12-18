from dataclasses import dataclass


@dataclass(frozen=True)
class Card:
    """Content shown as icon and text lines, like Quick Look does for folders."""
    lines: tuple[str, ...]
