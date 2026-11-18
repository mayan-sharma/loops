"""The document tree: a ``Document`` holds top-level ``Section`` objects, each of which
holds its own child sections.

Every traversal here uses an explicit stack, so trees of any depth work without
touching the interpreter's recursion limit.
"""


def _preorder(sections):
    stack = list(reversed(sections))
    while stack:
        section = stack.pop()
        yield section
        stack.extend(reversed(section.children))


def _subtree_count(sections):
    total = 0
    stack = list(sections)
    while stack:
        section = stack.pop()
        total += 1
        stack.extend(section.children)
    return total


def _subtree_height(sections):
    best = 0
    stack = [(section, 1) for section in sections]
    while stack:
        section, level = stack.pop()
        if level > best:
            best = level
        for child in section.children:
            stack.append((child, level + 1))
    return best


def _clone_all(sections):
    copies = [Section(s.title, id=s.id, body=s.body) for s in sections]
    stack = list(zip(sections, copies))
    while stack:
        original, copy = stack.pop()
        for child in original.children:
            child_copy = Section(child.title, id=child.id, body=child.body)
            copy.children.append(child_copy)
            stack.append((child, child_copy))
    return copies


def _equal_lists(left, right):
    if len(left) != len(right):
        return False
    stack = list(zip(left, right))
    while stack:
        a, b = stack.pop()
        if a is b:
            continue
        if not isinstance(a, Section) or not isinstance(b, Section):
            if a != b:
                return False
            continue
        if (a.title != b.title or a.id != b.id or a.body != b.body
                or len(a.children) != len(b.children)):
            return False
        stack.extend(zip(a.children, b.children))
    return True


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
        return _preorder([self])

    def count(self):
        """Number of sections in this subtree, this one included."""
        return _subtree_count([self])

    def height(self):
        """Levels in this subtree: 1 for a section without children."""
        return _subtree_height([self])

    def find(self, title):
        """The first section (in document order) with this exact title, or None."""
        for section in _preorder([self]):
            if section.title == title:
                return section
        return None

    def clone(self):
        """A deep copy of this subtree."""
        return _clone_all([self])[0]

    def __eq__(self, other):
        if not isinstance(other, Section):
            return NotImplemented
        return _equal_lists([self], [other])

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
        return _preorder(self.sections)

    def count(self):
        return _subtree_count(self.sections)

    def height(self):
        return _subtree_height(self.sections)

    def find(self, title):
        for section in _preorder(self.sections):
            if section.title == title:
                return section
        return None

    def clone(self):
        return Document(_clone_all(self.sections), meta=self.meta)

    def __eq__(self, other):
        if not isinstance(other, Document):
            return NotImplemented
        return self.meta == other.meta and _equal_lists(self.sections, other.sections)

    __hash__ = None

    def __repr__(self):
        return f"Document(sections={len(self.sections)}, meta={self.meta!r})"
