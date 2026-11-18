"""A tiny static-site generator for a subset of markdown."""

from .render import render
from .site import build_page, build_site

__all__ = ["render", "build_page", "build_site"]
