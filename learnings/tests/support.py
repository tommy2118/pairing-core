"""What the learnings specs share: temporary stores, finding and promotion files, and running a
bin/ script as a process the way a skill runs it."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}
KINDS = (
    "# Finding kinds\n\n"
    "- second-name: a second name for an existing idea [x] (default: plan)\n"
    "- layered-fix: a fix on a fix [y] (default: branch)\n"
    "- race: two runs collide [z] (default: branch)\n"
)


def load(script):
    loader = importlib.machinery.SourceFileLoader(script.replace("-", "_"), str(ROOT / "bin" / script))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True,
        env={**os.environ, **GIT_ENV},
    ).stdout.strip()


def make_store(path, kinds=None):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "master")
    git(path, "commit", "-q", "--allow-empty", "-m", "start")
    if kinds:
        (path / "kinds.md").write_text(kinds)
        git(path, "add", "kinds.md")
        git(path, "commit", "-q", "-m", "kinds")
    return path


def write_finding(store, name, kind="second-name", found_on="2026-11-01", stage="branch",
                  earliest_stage="plan", outcome="open", repo="personal-app", change="feature/x", where="a.rb:1",
                  source="s"):
    directory = store / "findings"
    directory.mkdir(exist_ok=True)
    path = directory / f"{name}.md"
    path.write_text(
        f"---\nfound_on: {found_on}\nrepo: {repo}\nchange: {change}\nstage: {stage}\nkind: {kind}\n"
        f"source_lens: pre-review\noutcome: {outcome}\nearliest_stage: {earliest_stage}\n"
        f"where: {where}\nsource: {source}\n---\n\nSummary of {name}.\n"
    )
    return path


def write_promotion(store, name, kind="second-name", state="landed", proposed_on="2026-10-20",
                    landed_on="2026-10-21", pattern="a pattern", companion_of=None, findings=()):
    directory = store / "promotions"
    directory.mkdir(exist_ok=True)
    path = directory / f"{name}.md"
    extra = f"companion_of: {companion_of}\n" if companion_of else ""
    path.write_text(
        f"---\nkind: {kind}\npattern: {pattern}\ntarget: /t/brief.md\nanchor: ## Lens 1\nstate: {state}\n"
        f"proposed_on: {proposed_on}\nlanded_on: {landed_on}\nwork_evidence: 0\n{extra}---\n\n"
        "## Before\n\nold\n\n## After\n\nnew\n\n## Findings\n\n" + "".join(f"- {p}\n" for p in findings)
    )
    return path


def write_stores_config(path, work_store=None, work_scope=None):
    """The machine's stores config, as ~/.config/learnings/stores holds it."""
    lines = [f"work_store = {work_store}\n", f"work_scope = {work_scope}\n"] if work_store else []
    path.write_text("# stores for this spec\n" + "".join(lines))
    return path


def run(script, *args, env=None, stdin=None):
    return subprocess.run(
        [sys.executable, str(ROOT / "bin" / script), *args],
        input=json.dumps(stdin) if stdin is not None else None, capture_output=True, text=True,
        env={**os.environ, **GIT_ENV, **(env or {})},
    )


def make_repo(path, branch="feature/retention", origin=None):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "master")
    git(path, "commit", "-q", "--allow-empty", "-m", "start")
    if origin:
        git(path, "remote", "add", "origin", origin)
    if branch:
        git(path, "switch", "-q", "-c", branch)
    return path
