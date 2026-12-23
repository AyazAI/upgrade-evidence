"""Read the maintainer's reference file (evidence.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_NAME = "evidence.toml"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Limit:
    absolute: float
    relative: float

    def allowed(self, baseline: float) -> float:
        return max(self.absolute, self.relative * abs(baseline))


@dataclass(frozen=True)
class Reference:
    name: str
    script: str
    default_limit: Limit
    limits: dict[str, Limit]

    def limit_for(self, result: str) -> Limit:
        return self.limits.get(result, self.default_limit)


@dataclass(frozen=True)
class Config:
    requirements: str
    repeats: int
    timeout: float
    protected: tuple[str, ...]
    references: tuple[Reference, ...]


def _limit(table: dict, where: str) -> Limit:
    unknown = set(table) - {"absolute", "relative"}
    if unknown:
        raise ConfigError(f"{where}: unknown limit setting {sorted(unknown)}")
    if not table:
        raise ConfigError(f"{where}: set 'absolute', 'relative' or both")
    values = []
    for key in ("absolute", "relative"):
        value = table.get(key, 0.0)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < float("inf"):
            raise ConfigError(f"{where}: '{key}' must be a finite number, zero or more")
        values.append(float(value))
    return Limit(*values)


def _inside(root: Path, relative: str, where: str) -> str:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ConfigError(f"{where}: '{relative}' is outside the project")
    if not path.exists():
        raise ConfigError(f"{where}: '{relative}' does not exist")
    return path.relative_to(root.resolve()).as_posix()


def load(root: Path) -> Config:
    path = root / CONFIG_NAME
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"no {CONFIG_NAME} in {root}") from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{CONFIG_NAME}: {error}") from None

    repeats = data.get("repeats", 3)
    if isinstance(repeats, bool) or not isinstance(repeats, int) or repeats < 2:
        raise ConfigError("'repeats' must be 2 or more, so normal variation can be measured")

    references = []
    for entry in data.get("reference", []):
        name = entry.get("name")
        if not name or "script" not in entry:
            raise ConfigError("every [[reference]] needs a 'name' and a 'script'")
        references.append(
            Reference(
                name=name,
                script=_inside(root, entry["script"], name),
                default_limit=_limit(entry.get("limit", {}), name),
                limits={
                    key: _limit(value, f"{name}.{key}")
                    for key, value in entry.get("limits", {}).items()
                },
            )
        )
    if not references:
        raise ConfigError("list at least one [[reference]] calculation")
    if len({r.name for r in references}) != len(references):
        raise ConfigError("reference names must be unique")

    extra = [_inside(root, item, "protected") for item in data.get("protected", [])]
    protected = dict.fromkeys([CONFIG_NAME, *(r.script for r in references), *extra])
    return Config(
        requirements=_inside(root, data.get("requirements", "requirements.txt"), "requirements"),
        repeats=repeats,
        timeout=float(data.get("timeout_seconds", 600)),
        protected=tuple(protected),
        references=tuple(references),
    )
