"""The document tree: a ``Document`` holds top-level ``Section`` objects, each of which
holds its own child sections."""


class Section:
    """One section of an outline: a title, an optional explicit id, body lines, children."""

    __slots__ = ("title", "id", "body", "children")

    def __init__(self, title, *, id=None, body=(), children=()):
        self.title = title
        self.id = id
        self.body = list(body)
        self.children = list(children)

    def add(self, child):
        """Append ``child`` and return it, so trees can be built fluently."""
        self.children.append(child)
        return child

    def walk(self):
        """Yield this section and all of its descendants in document order."""
        yield self
        for child in self.children:
            yield from child.walk()

    def count(self):
        """Number of sections in this subtree, this one included."""
        return 1 + sum(child.count() for child in self.children)

    def height(self):
        """Levels in this subtree: 1 for a section without children."""
        if not self.children:
            return 1
        return 1 + max(child.height() for child in self.children)

    def find(self, title):
        """The first section (in document order) with this exact title, or None."""
        if self.title == title:
            return self
        for child in self.children:
            found = child.find(title)
            if found is not None:
                return found
        return None

    def clone(self):
        """A deep copy of this subtree."""
        return Section(self.title, id=self.id, body=self.body,
                       children=[child.clone() for child in self.children])

    def __eq__(self, other):
        if not isinstance(other, Section):
            return NotImplemented
        return (self.title == other.title and self.id == other.id
                and self.body == other.body and self.children == other.children)

    __hash__ = None

    def __repr__(self):
        return f"Section({self.title!r}, children={len(self.children)})"


class Document:
    """A whole outline: metadata (``%key value`` header lines) and top-level sections."""

    def __init__(self, sections=(), meta=None):
        self.sections = list(sections)
        self.meta = dict(meta or {})

    def walk(self):
        """Every section in document order."""
        for section in self.sections:
            yield from section.walk()

    def count(self):
        return sum(section.count() for section in self.sections)

    def height(self):
        return max((section.height() for section in self.sections), default=0)

    def find(self, title):
        for section in self.sections:
            found = section.find(title)
            if found is not None:
                return found
        return None

    def clone(self):
        return Document([section.clone() for section in self.sections], meta=self.meta)

    def __eq__(self, other):
        if not isinstance(other, Document):
            return NotImplemented
        return self.meta == other.meta and self.sections == other.sections

    __hash__ = None

    def __repr__(self):
        return f"Document(sections={len(self.sections)}, meta={self.meta!r})"
