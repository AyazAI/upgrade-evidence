"""Compare results before and after an upgrade. Plain arithmetic, no AI."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from statistics import median

from .config import Config, Limit

Runs = dict[str, list[dict[str, float]]]


class Verdict(Enum):
    SAME = "within limit"
    MOVED = "MOVED"
    NOISY = "TOO NOISY TO JUDGE"
    MISSING = "MISSING"
    NEW = "NEW, NOT CHECKED"


@dataclass(frozen=True)
class Finding:
    reference: str
    result: str
    before: float | None
    after: float | None
    allowed: float | None
    noise: float | None
    verdict: Verdict

    @property
    def passed(self) -> bool:
        return self.verdict is Verdict.SAME


def _spread(values: list[float]) -> float:
    if all(math.isfinite(v) for v in values):
        return max(values) - min(values)
    same = all(v == values[0] or (math.isnan(v) and math.isnan(values[0])) for v in values)
    return 0.0 if same else math.inf


def _judge(before: list[float], after: list[float], limit: Limit) -> tuple[float, float, float, float, Verdict]:
    old, new = median(before), median(after)
    noise = max(_spread(before), _spread(after))
    if not (math.isfinite(old) and math.isfinite(new)):
        both_nan = math.isnan(old) and math.isnan(new)
        verdict = Verdict.NOISY if noise else Verdict.SAME if both_nan or old == new else Verdict.MOVED
        return old, new, 0.0, noise, verdict
    allowed = limit.allowed(old)
    difference = abs(new - old)
    if noise > allowed:
        # A shift larger than the limit and the noise together is still a clear change.
        verdict = Verdict.MOVED if difference > allowed + noise else Verdict.NOISY
    else:
        verdict = Verdict.MOVED if difference > allowed else Verdict.SAME
    return old, new, allowed, noise, verdict


def compare(config: Config, before: Runs, after: Runs) -> list[Finding]:
    findings = []
    for reference in config.references:
        old_runs, new_runs = before[reference.name], after[reference.name]
        names = dict.fromkeys([*old_runs[0], *new_runs[0]])
        for name in names:
            if name not in new_runs[0]:
                value = median(run[name] for run in old_runs)
                findings.append(Finding(reference.name, name, value, None, None, None, Verdict.MISSING))
            elif name not in old_runs[0]:
                value = median(run[name] for run in new_runs)
                findings.append(Finding(reference.name, name, None, value, None, None, Verdict.NEW))
            else:
                judged = _judge(
                    [run[name] for run in old_runs], [run[name] for run in new_runs], reference.limit_for(name)
                )
                findings.append(Finding(reference.name, name, *judged))
    return findings
