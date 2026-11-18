"""Build commands for the example site. Each takes (inputs, output) as pathlib.Paths."""


def concat(inputs, output):
    output.write_text("".join(p.read_text(encoding="utf-8") for p in inputs), encoding="utf-8")


def sitemap(inputs, output):
    lines = [f"{p.name}: {len(p.read_text(encoding='utf-8').splitlines())} lines" for p in inputs]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def wordcount(inputs, output):
    words = sum(len(p.read_text(encoding="utf-8").split()) for p in inputs)
    output.write_text(f"{words} words\n", encoding="utf-8")
