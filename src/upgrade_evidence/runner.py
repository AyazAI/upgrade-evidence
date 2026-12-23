"""Build environments and run reference calculations in them."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .config import Config

SECRET = re.compile(r"TOKEN|SECRET|PASSWORD|API_?KEY|CREDENTIAL", re.IGNORECASE)


class RunError(RuntimeError):
    pass


def clean_environment() -> dict[str, str]:
    """Environment for reference runs: no Python overrides and no secrets."""
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("PYTHON") and key != "VIRTUAL_ENV" and not SECRET.search(key)
    }


def _run(command: list[str], what: str, **options) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, **options)
    except subprocess.TimeoutExpired:
        raise RunError(f"{what}: timed out") from None
    except OSError as error:
        raise RunError(f"{what}: {error}") from None
    if done.returncode:
        tail = (done.stderr or done.stdout).strip()[-1500:]
        raise RunError(f"{what}: exit code {done.returncode}\n{tail}")
    return done.stdout


def build_environment(requirements: Path, target: Path, python: str) -> Path:
    """Create a fresh environment with uv and return its Python."""
    _run(["uv", "venv", "--quiet", "--python", python, str(target)], "create environment")
    interpreter = target / "bin" / "python"
    _run(
        ["uv", "pip", "install", "--quiet", "--python", str(interpreter), "-r", str(requirements)],
        f"install {requirements.name}",
        cwd=requirements.parent,
    )
    return interpreter


def installed_versions(interpreter: Path) -> dict[str, str]:
    listing = _run(["uv", "pip", "freeze", "--python", str(interpreter)], "list packages")
    pairs = (line.split("==", 1) for line in listing.splitlines() if "==" in line)
    return {name: version for name, version in pairs}


def _parse(output: str, name: str) -> dict[str, float]:
    lines = output.strip().splitlines()
    try:
        data = json.loads(lines[-1])
    except (IndexError, json.JSONDecodeError):
        raise RunError(f"{name}: the last line printed must be a JSON object of numbers") from None
    if not isinstance(data, dict) or not data:
        raise RunError(f"{name}: the last line printed must be a non-empty JSON object")
    for key, value in data.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RunError(f"{name}: result '{key}' is not a number")
    return {key: float(value) for key, value in data.items()}


def run_references(config: Config, root: Path, interpreter: Path) -> dict[str, list[dict[str, float]]]:
    """Run every reference calculation several times. Returns name -> list of results."""
    results = {}
    for reference in config.references:
        runs = []
        for _ in range(config.repeats):
            output = _run(
                [str(interpreter), reference.script],
                reference.name,
                cwd=root,
                env=clean_environment(),
                timeout=config.timeout,
            )
            runs.append(_parse(output, reference.name))
        if any(run.keys() != runs[0].keys() for run in runs):
            raise RunError(f"{reference.name}: result names differ between runs")
        results[reference.name] = runs
    return results
