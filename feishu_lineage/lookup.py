"""Shared lookups for analysis dicts and A1 column letters."""
from __future__ import annotations


def find_sheet(analysis: dict, title: str) -> dict | None:
    for sheet in analysis.get("sheets") or []:
        if sheet.get("title") == title:
            return sheet
    return None


def find_column(sheet: dict, letter: str) -> dict | None:
    wanted = str(letter or "").strip().upper()
    for col in sheet.get("columns") or []:
        if str(col.get("letter") or "").upper() == wanted:
            return col
    return None


def column_index(letter: str) -> int:
    """A1 column letters -> 1-based index (A=1, Z=26, AA=27)."""
    value = 0
    for char in str(letter or "").upper():
        if "A" <= char <= "Z":
            value = value * 26 + (ord(char) - 64)
    return value


def index_to_column(index: int) -> str:
    """1-based index -> A1 column letters (1->A, 27->AA)."""
    value = max(1, int(index))
    out = ""
    while value > 0:
        value -= 1
        out = chr(65 + (value % 26)) + out
        value //= 26
    return out
