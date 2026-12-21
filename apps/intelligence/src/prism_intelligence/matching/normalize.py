"""Normalization for identifiers and supplier/product strings."""

from __future__ import annotations

import re

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_MULTI_SPACE = re.compile(r"\s+")


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    text = value.lower().strip()
    text = _MULTI_SPACE.sub(" ", text)
    return text


def normalize_identifier(value: str | None) -> str:
    if not value:
        return ""
    text = value.lower().strip()
    text = re.sub(r"[\s\-_./\\]+", "", text)
    return text


def normalize_sku(value: str | None) -> str:
    if not value:
        return ""
    text = value.upper().strip()
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-{2,}", "-", text)
    return text


def tokens_for_fuzzy(value: str | None) -> str:
    if not value:
        return ""
    return _NON_ALNUM.sub(" ", normalize_text(value)).strip()