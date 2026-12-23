"""Keep the agent away from the files that define what counts as correct."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path


def _files(root: Path, protected: tuple[str, ...]):
    for item in protected:
        path = root / item
        if path.is_dir() and not path.is_symlink():
            yield from (p for p in sorted(path.rglob("*")) if "__pycache__" not in p.parts and not p.is_dir())
        elif path.exists() or path.is_symlink():
            yield path


def fingerprint(root: Path, protected: tuple[str, ...]) -> dict[str, str]:
    result = {}
    for path in _files(root, protected):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[name] = f"link:{path.readlink()}"
        else:
            result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def changed(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))


def restore(original: Path, target: Path, protected: tuple[str, ...]) -> None:
    """Put the maintainer's own protected files back over the agent's copy."""
    for item in protected:
        source, destination = original / item, target / item
        if destination.is_dir() and not destination.is_symlink():
            shutil.rmtree(destination)
        elif destination.exists() or destination.is_symlink():
            destination.unlink()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)
