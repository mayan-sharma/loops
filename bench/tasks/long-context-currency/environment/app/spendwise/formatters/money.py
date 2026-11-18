"""Turning integer cents into display strings."""

from __future__ import annotations


def format_money(cents: int) -> str:
    """Format USD cents for display: 123456 -> "$1,234.56", -500 -> "-$5.00"."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}${whole:,}.{frac:02d}"


def format_plain(cents: int) -> str:
    """Machine-friendly amount without symbol or separators: 123456 -> "1234.56"."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


def format_percent(value: float) -> str:
    """42.25 -> "42.3%" (one decimal place)."""
    return f"{value:.1f}%"


def format_count(count: int, noun: str) -> str:
    """format_count(1, "expense") -> "1 expense"; 3 -> "3 expenses"."""
    return f"{count} {noun}" + ("" if count == 1 else "s")
