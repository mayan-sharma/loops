"""Thin wrapper around Harbor for the loops bench (Python 3.12, standard library only).

Tasks live in tasks/<id>/ in Harbor's task format (see TASK_FORMAT.md). Harbor does the
real work: it builds each task's container, runs an agent in it, then uploads the hidden
tests and runs them. This script adds what Harbor does not know about:

  precheck  Host only, no Docker. Static checks on every task, then a "null run" (hidden
            tests against the untouched repo: at least one must fail) and an "oracle run"
            (solve.sh applied: every test must pass). Writes tests/expected.json, the
            fail_to_pass / pass_to_pass test ids.
  validate  Docker. The same two runs, for real: `harbor run -a oracle` must score 1 and
            `harbor run -a nop` must score 0 on every task. Rewrites expected.json from
            the junit files of those jobs.
  run       Picks tasks by tier and held-out flag, builds the `harbor run` command with the
            agent's arguments from agents/presets.py, runs it and reports on the job.
  report    Reads one or more Harbor job directories and writes <job>/report.md: per-task
            passes, pass@1 with a task-bootstrap 95% CI, pass^k, breakdowns, timings,
            token use, pass-to-pass regressions, and a paired comparison of two agents.

Harbor's job layout (harbor/job.py, harbor/models/trial/paths.py):
  jobs/<job-name>/result.json             JobResult (job-level stats)
  jobs/<job-name>/<trial-name>/result.json   TrialResult, one per task x attempt
  jobs/<job-name>/<trial-name>/verifier/junit.xml   written by our tests/test.sh
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS = HERE / "tasks"
JOBS = HERE / "jobs"
VENV = HERE / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PYTEST_VERSION = "8.4.1"
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261113

DOCKERFILE_TEMPLATE = """FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git \\
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pytest==8.4.1
WORKDIR /app
COPY app/ /app/
"""

ALLOWED_METADATA = {
    "category": {"smoke", "swe", "terminal", "debug", "long-context"},
    "difficulty": {"easy", "medium", "hard"},
    "tier": {"quick", "full"},
    "held_out": {True, False},
    "source": {"authored", "exercism/python (MIT)"},
}


# ---------------------------------------------------------------------------------------
# Tasks


@dataclass
class Task:
    id: str
    path: Path
    meta: dict = field(default_factory=dict)

    @property
    def tests(self) -> Path:
        return self.path / "tests"

    @property
    def expected_path(self) -> Path:
        return self.tests / "expected.json"


def load_task(path: Path) -> Task:
    try:
        config = tomllib.loads((path / "task.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        config = {}
    return Task(path.name, path, config.get("metadata", {}))


def all_tasks() -> list[Task]:
    return [load_task(p) for p in sorted(TASKS.iterdir()) if p.is_dir()]


def parse_names(text: str | None) -> list[str]:
    return [n.strip() for n in (text or "").split(",") if n.strip()]


def pick_tasks(names: list[str]) -> list[Task]:
    """All tasks, or the named ones (unknown names are an error)."""
    tasks = all_tasks()
    if not names:
        return tasks
    by_id = {t.id: t for t in tasks}
    unknown = [n for n in names if n not in by_id]
    if unknown:
        sys.exit(f"unknown task(s): {', '.join(unknown)}")
    return [by_id[n] for n in names]


def read_expected(task: Task) -> dict | None:
    try:
        return json.loads(task.expected_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_expected(task: Task, f2p: list[str], p2p: list[str]) -> None:
    text = json.dumps({"fail_to_pass": sorted(f2p), "pass_to_pass": sorted(p2p)}, indent=2)
    task.expected_path.write_bytes((text + "\n").encode("utf-8"))


# ---------------------------------------------------------------------------------------
# Static checks


def static_problems(task: Task) -> list[str]:
    """Everything wrong with a task's files that can be seen without running anything."""
    problems = metadata_problems(task)
    p = task.path
    for rel in ("instruction.md", "environment/Dockerfile", "tests/test.sh", "solution/solve.sh"):
        if not (p / rel).is_file():
            problems.append(f"missing {rel}")
    if not (p / "environment" / "app").is_dir():
        problems.append("missing environment/app/")
    if (p / "instruction.md").is_file() and not (p / "instruction.md").read_text(encoding="utf-8").strip():
        problems.append("instruction.md is empty")
    dockerfile = p / "environment" / "Dockerfile"
    if dockerfile.is_file() and not dockerfile.read_bytes().decode("utf-8", "replace").startswith(DOCKERFILE_TEMPLATE):
        problems.append("Dockerfile does not start with the shared template")
    problems += shell_problems(task)
    problems += build_output_problems(task)
    problems += test_name_problems(task)
    return problems


def metadata_problems(task: Task) -> list[str]:
    if not (task.path / "task.toml").is_file():
        return ["missing task.toml"]
    if not task.meta:
        return ["task.toml has no [metadata] (or does not parse)"]
    problems = []
    for key, allowed in ALLOWED_METADATA.items():
        if key not in task.meta:
            problems.append(f"metadata.{key} missing")
        elif not any(task.meta[key] == a and type(task.meta[key]) is type(a) for a in allowed):
            problems.append(f"metadata.{key} = {task.meta[key]!r} not allowed")
    return problems


def shell_problems(task: Task) -> list[str]:
    problems = []
    for sh in sorted(task.path.rglob("*.sh")):
        data = sh.read_bytes()
        rel = sh.relative_to(task.path).as_posix()
        if b"\r" in data:
            problems.append(f"{rel} has CR line endings")
        if not data.startswith(b"#!/bin/bash\n"):
            problems.append(f"{rel} does not start with #!/bin/bash")
    solve = task.path / "solution" / "solve.sh"
    if solve.is_file() and '"${APP_DIR:-/app}"' not in solve.read_text(encoding="utf-8"):
        problems.append('solve.sh does not cd "${APP_DIR:-/app}"')
    test_sh = task.path / "tests" / "test.sh"
    if test_sh.is_file() and "--junitxml=/logs/verifier/junit.xml" not in test_sh.read_text(encoding="utf-8"):
        problems.append("test.sh does not write /logs/verifier/junit.xml")
    return problems


def build_output_problems(task: Task) -> list[str]:
    junk = [p for p in task.path.rglob("*")
            if p.name in ("__pycache__", ".pytest_cache") or p.suffix == ".pyc"]
    return [f"build output: {p.relative_to(task.path).as_posix()}" for p in junk]


def test_name_problems(task: Task) -> list[str]:
    if not task.tests.is_dir():
        return []
    files = [p.name for p in task.tests.rglob("test*.py")]
    problems = [f"tests/{n} is not named test_hidden_*.py" for n in files
                if not n.startswith("test_hidden_")]
    if not any(n.startswith("test_hidden_") for n in files):
        problems.append("no tests/test_hidden_*.py")
    return problems


# ---------------------------------------------------------------------------------------
# Junit: test ids and outcomes


def normalize_id(classname: str, name: str) -> str:
    """Junit (classname, name) -> 'test_hidden_x.py::Class::test_name'.

    pytest writes classname as the dotted file path plus classes. The part before the
    test_hidden_* module depends on the rootdir (host vs container), so it is dropped.
    """
    parts = classname.split(".") if classname else []
    start = next((i for i in range(len(parts) - 1, -1, -1)
                  if parts[i].startswith("test_hidden_")), None)
    if start is None:
        return "::".join([*parts, name])
    return "::".join([parts[start] + ".py", *parts[start + 1:], name])


def junit_outcomes(path: Path) -> dict[str, str] | None:
    """Test id -> 'passed' | 'failed' | 'skipped', or None if the file is missing/bad."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    outcomes = {}
    for case in root.iter("testcase"):
        tid = normalize_id(case.get("classname", ""), case.get("name", ""))
        tags = {child.tag for child in case}
        if tags & {"failure", "error"}:
            outcomes[tid] = "failed"
        elif "skipped" in tags:
            outcomes[tid] = "skipped"
        else:
            outcomes[tid] = "passed"
    return outcomes


def split_expected(before: dict[str, str], after: dict[str, str]) -> tuple[list[str], list[str]]:
    """fail_to_pass and pass_to_pass ids from the unchanged repo (before) and the oracle (after).

    Ids come from the oracle run because a broken repo can fail at collection time and
    report one error per file instead of one result per test.
    """
    passing = [tid for tid, o in after.items() if o == "passed"]
    f2p = [tid for tid in passing if before.get(tid) != "passed"]
    p2p = [tid for tid in passing if before.get(tid) == "passed"]
    return f2p, p2p


# ---------------------------------------------------------------------------------------
# precheck: host-only null and oracle runs


def ensure_venv() -> None:
    """bench/.venv with the pytest version the containers use."""
    if not VENV_PY.exists():
        print(f"creating {VENV} ...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    version = subprocess.run([str(VENV_PY), "-c", "import pytest; print(pytest.__version__)"],
                             capture_output=True, text=True).stdout.strip()
    if version != PYTEST_VERSION:
        print(f"installing pytest=={PYTEST_VERSION} into {VENV} (found {version or 'none'}) ...")
        subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", f"pytest=={PYTEST_VERSION}"],
                       check=True)


def find_bash() -> str:
    """Git Bash on Windows (System32\\bash.exe is WSL, which cannot see these paths)."""
    if os.name == "nt" and (git := shutil.which("git")):
        for candidate in (Path(git).parent.parent / "bin" / "bash.exe",
                          Path(git).parent / "bash.exe"):
            if candidate.exists():
                return str(candidate)
    found = shutil.which("bash")
    if not found:
        sys.exit("bash not found (install Git for Windows)")
    return found


def host_pytest(task: Task, app: Path, junit: Path) -> subprocess.CompletedProcess:
    """Runs the hidden tests against app/ the way tests/test.sh does in the container."""
    ini = task.tests / "pytest.ini"
    if not ini.exists():  # keep pytest from picking up an ini file above the task
        ini = app.parent / "empty-pytest.ini"
        ini.write_text("[pytest]\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(app), PYTHONDONTWRITEBYTECODE="1")
    cmd = [str(VENV_PY), "-m", "pytest", str(task.tests), "-p", "no:cacheprovider",
           "--import-mode=importlib", "-q", f"--junitxml={junit}",
           # Root, conftest boundary and ini as in the container, where /tests has no parent
           # directories to search. Without --confcutdir pytest walks up from the ini file.
           f"--rootdir={task.tests}", f"--confcutdir={task.tests}", "-c", str(ini)]
    return subprocess.run(cmd, cwd=app, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600)


def fresh_app(task: Task, scratch: Path, name: str) -> Path:
    app = scratch / name / "app"
    shutil.copytree(task.path / "environment" / "app", app)
    return app


def null_run(task: Task, scratch: Path) -> dict[str, str]:
    app = fresh_app(task, scratch, "null")
    host_pytest(task, app, scratch / "null" / "junit.xml")
    return junit_outcomes(scratch / "null" / "junit.xml") or {}


def oracle_run(task: Task, scratch: Path) -> tuple[dict[str, str], str]:
    """Outcomes after solve.sh, plus a short error if solve.sh itself failed."""
    app = fresh_app(task, scratch, "oracle")
    env = dict(os.environ, APP_DIR=app.as_posix(),
               SOLUTION_DIR=(task.path / "solution").resolve().as_posix())
    solve = subprocess.run([find_bash(), (task.path / "solution" / "solve.sh").as_posix()],
                           env=env, cwd=app, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
    if solve.returncode != 0:
        tail = (solve.stderr or solve.stdout).strip().splitlines()[-1:] or ["?"]
        return {}, f"solve.sh exit {solve.returncode}: {tail[0][:80]}"
    host_pytest(task, app, scratch / "oracle" / "junit.xml")
    return junit_outcomes(scratch / "oracle" / "junit.xml") or {}, ""


def count(outcomes: dict[str, str], outcome: str) -> int:
    return sum(1 for o in outcomes.values() if o == outcome)


def precheck_task(task: Task, write: bool) -> dict:
    row = {"task": task.id, "static": "ok", "null": "-", "oracle": "-", "ok": False, "notes": ""}
    problems = static_problems(task)
    if problems:
        row["static"] = f"{len(problems)} problem(s)"
        row["notes"] = "; ".join(problems)
        return row
    with tempfile.TemporaryDirectory(prefix="bench-precheck-", ignore_cleanup_errors=True) as tmp:
        scratch = Path(tmp)
        before = null_run(task, scratch)
        after, solve_error = oracle_run(task, scratch)
    n_fail = len(before) - count(before, "passed")
    row["null"] = f"{n_fail}/{len(before)} fail"
    row["oracle"] = f"{count(after, 'passed')}/{len(after)} pass"
    notes = []
    if n_fail == 0:
        notes.append("null run: nothing fails")
    if solve_error:
        notes.append(solve_error)
    elif not after or count(after, "passed") != len(after):
        notes.append("oracle run: not every test passes")
    row["ok"] = not notes
    if row["ok"] and write:
        write_expected(task, *split_expected(before, after))
    row["notes"] = "; ".join(notes)
    return row


def cmd_precheck(args) -> int:
    ensure_venv()
    rows = [precheck_task(t, write=not args.no_write) for t in pick_tasks(parse_names(args.tasks))]
    print(markdown_table(["task", "static", "null", "oracle", "result", "notes"],
                         [[r["task"], r["static"], r["null"], r["oracle"],
                           "PASS" if r["ok"] else "FAIL", r["notes"]] for r in rows]))
    failed = sum(not r["ok"] for r in rows)
    print(f"\n{len(rows) - failed}/{len(rows)} tasks pass precheck")
    return 1 if failed else 0


# ---------------------------------------------------------------------------------------
# Harbor


def find_harbor() -> str:
    found = shutil.which("harbor")
    if found:
        return found
    for name in ("harbor.exe", "harbor"):
        candidate = Path.home() / ".local" / "bin" / name
        if candidate.exists():
            return str(candidate)
    sys.exit("harbor not found: install it with `uv tool install harbor`")


def harbor_env() -> dict[str, str]:
    """UTF-8 output (Harbor prints symbols a Windows console codepage cannot encode) and
    bench/ on PYTHONPATH so `--agent-import-path agents.loops_agent:LoopsAgent` resolves."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(HERE), os.environ.get("PYTHONPATH")]))
    return env


def run_harbor(args: list[str]) -> int:
    cmd = [find_harbor(), *args]
    print("+ " + " ".join(quote(a) for a in cmd), flush=True)
    return subprocess.run(cmd, cwd=HERE, env=harbor_env()).returncode


def quote(arg: str) -> str:
    return f'"{arg}"' if re.search(r"\s", arg) else arg


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def task_filters(tasks: list[Task]) -> list[str]:
    return [a for t in tasks for a in ("-i", t.id)]


# ---------------------------------------------------------------------------------------
# Reading Harbor job directories


@dataclass
class Trial:
    task: str
    agent: str
    model: str
    reward: float | None
    exception: str | None
    agent_seconds: float | None
    input_tokens: int | None
    output_tokens: int | None
    started_at: str
    junit: Path
    attempt: int = 0

    @property
    def label(self) -> str:
        return f"{self.agent} / {self.model}" if self.model else self.agent

    @property
    def passed(self) -> bool:
        return (self.reward or 0) >= 1

    @property
    def timed_out(self) -> bool:
        return self.exception == "AgentTimeoutError"

    @property
    def errored(self) -> bool:
        return self.exception is not None and not self.timed_out


def seconds_between(timing: dict | None) -> float | None:
    if not timing or not timing.get("started_at") or not timing.get("finished_at"):
        return None
    start = datetime.fromisoformat(timing["started_at"])
    end = datetime.fromisoformat(timing["finished_at"])
    return (end - start).total_seconds()


def model_name(result: dict) -> str:
    info = (result.get("agent_info") or {}).get("model_info")
    if info:
        return f"{info['provider']}/{info['name']}" if info.get("provider") else info["name"]
    return ((result.get("config") or {}).get("agent") or {}).get("model_name") or ""


def read_trial(trial_dir: Path) -> Trial | None:
    """One TrialResult (harbor/models/trial/result.py), or None if the dir is not a trial."""
    try:
        result = json.loads((trial_dir / "result.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if "task_name" not in result or "agent_info" not in result:
        return None
    rewards = (result.get("verifier_result") or {}).get("rewards") or {}
    reward = rewards.get("reward", next(iter(rewards.values()), None))
    agent_result = result.get("agent_result") or {}
    return Trial(
        task=result["task_name"],
        agent=result["agent_info"]["name"],
        model=model_name(result),
        reward=reward,
        exception=(result.get("exception_info") or {}).get("exception_type"),
        agent_seconds=seconds_between(result.get("agent_execution")),
        input_tokens=agent_result.get("n_input_tokens"),
        output_tokens=agent_result.get("n_output_tokens"),
        started_at=result.get("started_at") or "",
        junit=trial_dir / "verifier" / "junit.xml",
    )


def read_jobs(job_dirs: list[Path]) -> list[Trial]:
    trials = [t for job in job_dirs for d in sorted(job.iterdir()) if d.is_dir()
              if (t := read_trial(d))]
    number_attempts(trials)
    return trials


def number_attempts(trials: list[Trial]) -> None:
    """Harbor has no attempt field; attempts are the trials of one task+agent+model by start."""
    groups: dict[tuple, list[Trial]] = {}
    for t in trials:
        groups.setdefault((t.label, t.task), []).append(t)
    for group in groups.values():
        for i, t in enumerate(sorted(group, key=lambda t: t.started_at), 1):
            t.attempt = i


# ---------------------------------------------------------------------------------------
# validate: oracle and nop through Harbor


def cmd_validate(args) -> int:
    tasks = pick_tasks(parse_names(args.tasks))
    runs = {}
    for agent in ("oracle", "nop"):
        job = f"validate-{agent}-{stamp()}"
        code = run_harbor(["run", "-p", str(TASKS), "-a", agent, *task_filters(tasks), "-y",
                           "--job-name", job, "-o", str(JOBS), *args.harbor_args])
        if not (JOBS / job).is_dir():
            sys.exit(f"harbor exited {code} without creating {JOBS / job}")
        runs[agent] = {t.task: t for t in read_jobs([JOBS / job])}
    rows, failed = [], 0
    for task in tasks:
        oracle, nop = runs["oracle"].get(task.id), runs["nop"].get(task.id)
        notes = validate_notes(oracle, nop)
        if not notes:
            after, before = junit_outcomes(oracle.junit), junit_outcomes(nop.junit)
            if after is None or before is None:
                notes.append("junit.xml missing")
            else:
                write_expected(task, *split_expected(before, after))
        failed += bool(notes)
        rows.append([task.id, fmt_reward(oracle), fmt_reward(nop),
                     "FAIL" if notes else "PASS", "; ".join(notes)])
    print(markdown_table(["task", "oracle", "nop", "result", "notes"], rows))
    print(f"\n{len(tasks) - failed}/{len(tasks)} tasks valid")
    return 1 if failed else 0


def validate_notes(oracle: Trial | None, nop: Trial | None) -> list[str]:
    notes = []
    for name, trial, want in (("oracle", oracle, 1), ("nop", nop, 0)):
        if trial is None:
            notes.append(f"no {name} trial")
        elif trial.exception:
            notes.append(f"{name}: {trial.exception}")
        elif trial.reward != want:
            notes.append(f"{name} reward {trial.reward}, want {want}")
    return notes


def fmt_reward(trial: Trial | None) -> str:
    return "-" if trial is None or trial.reward is None else f"{trial.reward:g}"


# ---------------------------------------------------------------------------------------
# run: an agent over a tier


def select_for_run(tier: str, held_out: str, names: list[str]) -> list[Task]:
    """quick = tier quick; full and all = every tier. Held-out tasks only on request."""
    def wanted(t: Task) -> bool:
        if tier == "quick" and t.meta.get("tier") != "quick":
            return False
        is_held_out = bool(t.meta.get("held_out"))
        return {"exclude": not is_held_out, "include": True, "only": is_held_out}[held_out]

    tasks = [t for t in all_tasks() if wanted(t)]
    if names:
        chosen = {t.id: t for t in tasks}
        missing = [n for n in names if n not in chosen]
        if missing:
            sys.exit(f"not in --tier {tier} --held-out {held_out}: {', '.join(missing)}")
        tasks = [chosen[n] for n in names]
    return tasks


def load_harbor_args():
    """agents/presets.py:harbor_args(agent, model, base_url) -> list[str] (owned by the
    agent adapters), or a stand-in that explains what is missing."""
    sys.path.insert(0, str(HERE))
    try:
        from agents.presets import harbor_args
        return harbor_args
    except ModuleNotFoundError as e:
        if e.name not in ("agents", "agents.presets"):
            raise
        missing = str(e)

    def harbor_args(agent: str, model: str, base_url: str | None) -> list[str]:
        raise SystemExit(f"bench/agents/presets.py not usable ({missing}); it must define "
                         "harbor_args(agent, model, base_url) -> list[str]")
    return harbor_args


def cmd_run(args) -> int:
    tasks = select_for_run(args.tier, args.held_out, parse_names(args.tasks))
    if not tasks:
        sys.exit("no tasks selected")
    unvalidated = [t.id for t in tasks if read_expected(t) is None]
    if unvalidated:
        sys.exit(f"no tests/expected.json (run precheck/validate first): {', '.join(unvalidated)}")
    agent_args = load_harbor_args()(args.agent, args.model, args.base_url)
    safe_model = re.sub(r"[^A-Za-z0-9._-]+", "_", args.model)
    job = f"{args.agent}-{safe_model}-{stamp()}"
    code = run_harbor(["run", "-p", str(TASKS), *task_filters(tasks), "-k", str(args.k),
                       "-n", str(args.n), "-y", "--job-name", job, "-o", str(JOBS),
                       *agent_args, *args.harbor_args])
    if (JOBS / job).is_dir():
        report([JOBS / job])
    return code


# ---------------------------------------------------------------------------------------
# report


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else float("nan")


def bootstrap_ci(per_task: list[list[float]], statistic) -> tuple[float, float]:
    """95% percentile interval of statistic(resampled tasks), resampling whole tasks."""
    if not per_task:
        return float("nan"), float("nan")
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(per_task)
    stats = sorted(statistic([per_task[rng.randrange(n)] for _ in range(n)])
                   for _ in range(BOOTSTRAP_RESAMPLES))
    return stats[int(0.025 * len(stats))], stats[int(0.975 * len(stats)) - 1]


def pooled_mean(groups: list[list[float]]) -> float:
    """Mean over all trials of the given tasks."""
    return mean([x for g in groups for x in g])


def rewards_by_task(trials: list[Trial]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for t in trials:
        out.setdefault(t.task, []).append(float(t.reward or 0))
    return out


def task_meta(task_id: str) -> dict:
    path = TASKS / task_id
    return load_task(path).meta if path.is_dir() else {}


def test_counts(trial: Trial) -> tuple[int, int, int, int] | None:
    """(f2p passed, f2p total, p2p passed, p2p total), or None without expected.json/junit."""
    expected = read_expected(Task(trial.task, TASKS / trial.task))
    outcomes = junit_outcomes(trial.junit)
    if expected is None or outcomes is None:
        return None
    f2p, p2p = expected.get("fail_to_pass", []), expected.get("pass_to_pass", [])
    passed = lambda ids: sum(outcomes.get(i) == "passed" for i in ids)  # noqa: E731
    return passed(f2p), len(f2p), passed(p2p), len(p2p)


def pct(x: float) -> str:
    return "-" if x != x else f"{100 * x:.0f}%"


def agent_summary(trials: list[Trial]) -> dict:
    by_task = rewards_by_task(trials)
    groups = list(by_task.values())
    lo, hi = bootstrap_ci(groups, pooled_mean)
    times = [t.agent_seconds for t in trials if t.agent_seconds is not None]
    tokens_in = [t.input_tokens for t in trials if t.input_tokens is not None]
    tokens_out = [t.output_tokens for t in trials if t.output_tokens is not None]
    counts = [c for t in trials if (c := test_counts(t))]
    regressions = sum(1 for f_ok, f_n, p_ok, p_n in counts if f_ok == f_n and p_ok < p_n)
    return {
        "trials": len(trials),
        "tasks": len(by_task),
        "pass@1": pooled_mean(groups),
        "ci": (lo, hi),
        "pass^k": mean([float(all(r >= 1 for r in g)) for g in groups]),
        "k": max((len(g) for g in groups), default=0),
        "median_s": statistics.median(times) if times else None,
        "timeouts": sum(t.timed_out for t in trials),
        "errors": sum(t.errored for t in trials),
        "tokens_in": mean(tokens_in) if tokens_in else None,
        "tokens_out": mean(tokens_out) if tokens_out else None,
        "regressions": regressions,
        "graded": len(counts),
    }


def breakdown(trials: list[Trial], key: str) -> dict[str, float]:
    groups: dict[str, list[float]] = {}
    for t in trials:
        groups.setdefault(str(task_meta(t.task).get(key, "?")), []).append(float(t.reward or 0))
    return {k: mean(v) for k, v in sorted(groups.items())}


def paired_comparison(a: list[Trial], b: list[Trial]) -> tuple[float, float, float, int]:
    """Mean over shared tasks of (mean reward a - mean reward b), with a task-bootstrap CI."""
    ra, rb = rewards_by_task(a), rewards_by_task(b)
    diffs = [[mean(ra[t]) - mean(rb[t])] for t in sorted(ra.keys() & rb.keys())]
    lo, hi = bootstrap_ci(diffs, pooled_mean)
    return pooled_mean(diffs), lo, hi, len(diffs)


def report(job_dirs: list[Path]) -> str:
    trials = read_jobs(job_dirs)
    if not trials:
        sys.exit(f"no trial results in {', '.join(map(str, job_dirs))}")
    labels = list(dict.fromkeys(t.label for t in sorted(trials, key=lambda t: t.started_at)))
    by_label = {lab: [t for t in trials if t.label == lab] for lab in labels}
    lines = ["# Bench report", "", "Jobs: " + ", ".join(f"`{d.name}`" for d in job_dirs), ""]
    lines += per_task_section(trials, labels)
    lines += summary_section(by_label)
    lines += breakdown_section(by_label)
    if len(labels) >= 2:
        diff, lo, hi, n = paired_comparison(by_label[labels[0]], by_label[labels[1]])
        lines += ["## Paired comparison", "",
                  f"{labels[0]} minus {labels[1]} over {n} shared tasks: "
                  f"{100 * diff:+.1f} points (95% CI {100 * lo:+.1f} to {100 * hi:+.1f}).",
                  "Mean over tasks of the per-task difference in mean reward; "
                  "the interval resamples tasks.", ""]
    lines += ["pass@1 = mean reward over all trials, 95% CI from "
              f"{BOOTSTRAP_RESAMPLES:,} bootstrap resamples of tasks (seed {BOOTSTRAP_SEED}). "
              "pass^k = share of tasks where every attempt passed. "
              "p2p regressions = trials where every fail-to-pass test passed but a "
              "pass-to-pass test failed."]
    text = "\n".join(lines) + "\n"
    (job_dirs[0] / "report.md").write_bytes(text.encode("utf-8"))
    print(text)
    print(f"wrote {job_dirs[0] / 'report.md'}")
    return text


def per_task_section(trials: list[Trial], labels: list[str]) -> list[str]:
    rows = []
    for task in sorted({t.task for t in trials}):
        meta = task_meta(task)
        cells = []
        for lab in labels:
            ts = [t for t in trials if t.task == task and t.label == lab]
            cells.append(f"{sum(t.passed for t in ts)}/{len(ts)}" if ts else "-")
        rows.append([task, meta.get("category", "?"), meta.get("difficulty", "?"), *cells])
    return ["## Tasks (passes/attempts)", "",
            markdown_table(["task", "category", "difficulty", *labels], rows), ""]


def summary_section(by_label: dict[str, list[Trial]]) -> list[str]:
    rows = []
    for lab, ts in by_label.items():
        s = agent_summary(ts)
        rows.append([
            lab, str(s["tasks"]), str(s["trials"]),
            f"{pct(s['pass@1'])} ({pct(s['ci'][0])}-{pct(s['ci'][1])})",
            f"{pct(s['pass^k'])} (k={s['k']})",
            "-" if s["median_s"] is None else f"{s['median_s']:.0f}s",
            str(s["timeouts"]), str(s["errors"]),
            "-" if s["tokens_in"] is None else f"{s['tokens_in']:,.0f}",
            "-" if s["tokens_out"] is None else f"{s['tokens_out']:,.0f}",
            f"{s['regressions']}/{s['graded']}",
        ])
    return ["## Agents", "", markdown_table(
        ["agent / model", "tasks", "trials", "pass@1 (95% CI)", "pass^k", "median agent time",
         "timeouts", "errors", "mean input tokens", "mean output tokens", "p2p regressions"],
        rows), ""]


def breakdown_section(by_label: dict[str, list[Trial]]) -> list[str]:
    lines = []
    for key in ("difficulty", "category"):
        tables = {lab: breakdown(ts, key) for lab, ts in by_label.items()}
        values = sorted({v for t in tables.values() for v in t})
        rows = [[lab, *(pct(tables[lab].get(v, float("nan"))) for v in values)] for lab in tables]
        lines += [f"## pass@1 by {key}", "", markdown_table(["agent / model", *values], rows), ""]
    return lines


def cmd_report(args) -> int:
    dirs = [Path(d).resolve() for d in args.job_dirs]
    missing = [str(d) for d in dirs if not d.is_dir()]
    if missing:
        sys.exit(f"not a directory: {', '.join(missing)}")
    report(dirs)
    return 0


# ---------------------------------------------------------------------------------------
# CLI


def markdown_table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def parse_args(argv: list[str]) -> argparse.Namespace:
    # Everything after a bare `--` goes to harbor unchanged.
    extra: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("precheck", help="host-only static checks, null and oracle runs")
    p.add_argument("--tasks", help="comma-separated task ids (default: all)")
    p.add_argument("--no-write", action="store_true", help="do not write tests/expected.json")
    p.set_defaults(func=cmd_precheck)

    p = sub.add_parser("validate", help="oracle and nop through Harbor (needs Docker)")
    p.add_argument("--tasks", help="comma-separated task ids (default: all)")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("run", help="run an agent through Harbor, then report")
    p.add_argument("--agent", required=True, help="preset name from agents/presets.py")
    p.add_argument("--model", required=True)
    p.add_argument("--tier", choices=["quick", "full", "all"], default="quick")
    p.add_argument("--held-out", choices=["exclude", "include", "only"], default="exclude")
    p.add_argument("--tasks", help="comma-separated task ids within the selection")
    p.add_argument("-k", type=int, default=3, help="attempts per task")
    p.add_argument("-n", type=int, default=1, help="concurrent trials")
    p.add_argument("--base-url", help="model API base URL passed to the preset")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("report", help="summarize Harbor job directories")
    p.add_argument("job_dirs", nargs="+")
    p.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    args.harbor_args = extra
    return args


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
