"""Build order: dependencies before the targets that use them."""

from .errors import ConfigError


def build_order(project, requested=None):
    """Targets to visit, in order.

    ``requested`` (default: every rule, in build.json order) is walked depth-first; each
    target comes after the dependency targets among its inputs, which are visited in the
    order the rule lists them. Every target appears once.
    """
    if requested:
        for name in requested:
            if not project.is_target(name):
                raise ConfigError(f"unknown target {name}")
        roots = list(requested)
    else:
        roots = list(project.rules)

    order, done = [], set()

    def visit(name, path):
        if name in done:
            return
        if name in path:
            cycle = path[path.index(name):] + [name]
            raise ConfigError("dependency cycle: " + " -> ".join(cycle))
        path.append(name)
        for dep in project.rules[name].inputs:
            if project.is_target(dep):
                visit(dep, path)
        path.pop()
        done.add(name)
        order.append(name)

    for root in roots:
        visit(root, [])
    return order
