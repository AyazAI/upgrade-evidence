"""Command line entry point."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config as configuration
from . import protect, report, runner
from .compare import compare

IGNORED = shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache")

PASSED, NEEDS_REVIEW, BAD_SETUP = 0, 1, 2


def check(
    root: Path,
    agent: str | None,
    candidate: Path | None,
    python: str,
    keep: Path | None = None,
    build=runner.build_environment,
    versions=runner.installed_versions,
) -> tuple[int, str]:
    """Run the whole check. Returns an exit code and a Markdown report."""
    root = root.resolve()
    config = configuration.load(root)
    findings, before, after, tampered, error = [], {}, {}, [], None

    with tempfile.TemporaryDirectory(prefix="upgrade-evidence-") as scratch:
        original, upgraded = Path(scratch, "before"), Path(scratch, "after")
        shutil.copytree(root, original, ignore=IGNORED, symlinks=True)
        shutil.copytree(root, upgraded, ignore=IGNORED, symlinks=True)

        # The baseline is measured before the agent has run.
        old_python = build(original / config.requirements, Path(scratch, "env-before"), python)
        before = versions(old_python)
        old_runs = runner.run_references(config, original, old_python)

        if candidate:
            shutil.copyfile(candidate, upgraded / config.requirements)
        try:
            if agent:
                trusted = protect.fingerprint(root, config.protected)
                done = subprocess.run(agent, shell=True, cwd=upgraded)
                tampered = protect.changed(trusted, protect.fingerprint(upgraded, config.protected))
                if protect.changed(trusted, protect.fingerprint(root, config.protected)):
                    raise runner.RunError("the agent edited protected files in the original project")
                protect.restore(root, upgraded, config.protected)
                if done.returncode:
                    raise runner.RunError(f"the agent stopped with exit code {done.returncode}")
            new_python = build(upgraded / config.requirements, Path(scratch, "env-after"), python)
            after = versions(new_python)
            new_runs = runner.run_references(config, upgraded, new_python)
            findings = compare(config, old_runs, new_runs)
        except runner.RunError as problem:
            error = str(problem)
        if keep and not error:
            shutil.copytree(upgraded, keep, ignore=IGNORED, symlinks=True, dirs_exist_ok=True)

    text = report.render(findings, before, after, tampered, error, config.repeats)
    clean = not error and not tampered and all(f.passed for f in findings)
    return (PASSED if clean else NEEDS_REVIEW), text


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="upgrade-evidence", description=__doc__)
    parser.add_argument("project", type=Path, nargs="?", default=Path("."))
    parser.add_argument("--agent", help="command that upgrades the project; runs in a copy of it")
    parser.add_argument("--candidate", type=Path, help="upgraded requirements file to try")
    parser.add_argument("--python", default="3.12", help="Python version or path for both environments")
    parser.add_argument("--report", type=Path, help="write the report here as well as to the screen")
    parser.add_argument("--keep", type=Path, help="copy the upgraded project here")
    options = parser.parse_args(arguments)
    if not options.agent and not options.candidate:
        parser.error("give --agent, --candidate or both")

    try:
        code, text = check(options.project, options.agent, options.candidate, options.python, options.keep)
    except (configuration.ConfigError, runner.RunError) as problem:
        print(f"upgrade-evidence: could not measure the current project: {problem}", file=sys.stderr)
        return BAD_SETUP
    print(text)
    if options.report:
        options.report.write_text(text, encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
