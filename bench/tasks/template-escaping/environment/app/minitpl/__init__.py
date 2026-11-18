"""A tiny {{ variable|filter }} template engine with HTML auto-escaping."""

from .engine import Template, render
from .errors import TemplateError, UndefinedError
from .markup import escape

__all__ = ["Template", "TemplateError", "UndefinedError", "escape", "render"]
