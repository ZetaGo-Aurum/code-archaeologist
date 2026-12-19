"""Legacy helpers.

This module is intentionally unused so Code Archaeologist can report an
unreferenced module, an unused import and unused functions.
"""

from __future__ import annotations

import os  # unused import on purpose
import json


def format_money(cents: int) -> str:
    """Format an amount in cents as a dollar string."""
    return f"${cents / 100:.2f}"


def legacy_export(rows: list[dict], path: str) -> None:
    """Legacy export helper that nothing calls."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rows, handle)
        handle.write(os.linesep)


def unused_debug_dump(value: object) -> str:
    """Debug helper kept from an old investigation."""
    return json.dumps(value, default=str)
