import json

import pytest

from minibuild.cli import main

RULES_PY = '''
def concat(inputs, output):
    output.write_text("".join(p.read_text() for p in inputs))

def upper(inputs, output):
    output.write_text("".join(p.read_text() for p in inputs).upper())

def lines(inputs, output):
    output.write_text("".join(f"{p.name}:{len(p.read_text().splitlines())}\\n" for p in inputs))

def explode(inputs, output):
    raise RuntimeError("boom")

def lazy(inputs, output):
    pass
'''


class Project:
    def __init__(self, root, capsys):
        self.root = root
        self._capsys = capsys

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def read(self, name):
        return (self.root / name).read_text()

    def rules(self, rules, plugin=RULES_PY):
        self.write("rules.py", plugin)
        self.write("build.json", json.dumps({"rules": rules}, indent=2))

    def run(self, *args):
        self._capsys.readouterr()
        code = main(["--dir", str(self.root), *args])
        captured = self._capsys.readouterr()
        return code, captured.out.splitlines(), captured.err

    def build(self, *targets):
        code, out, err = self.run("build", *targets)
        assert code == 0, err
        return out


@pytest.fixture
def project(tmp_path, capsys):
    return Project(tmp_path, capsys)
