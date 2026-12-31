"""Zero-Token Deterministic JSON Auto-Healer (Python)."""

from __future__ import annotations

try:
    from .healer import JsonHealResult, auto_heal_json, repair_json_syntax, strip_markdown_and_preamble
except ImportError:  # Editable install resolving sibling src/healer.py
    from healer import JsonHealResult, auto_heal_json, repair_json_syntax, strip_markdown_and_preamble

__all__ = [
    "JsonHealResult",
    "auto_heal_json",
    "repair_json_syntax",
    "strip_markdown_and_preamble",
]
