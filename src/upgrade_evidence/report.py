"""Write the evidence report that goes on the pull request."""

from __future__ import annotations

from .compare import Finding


def _number(value: float | None) -> str:
    return "-" if value is None else f"{value:.6g}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render(
    findings: list[Finding],
    before: dict[str, str],
    after: dict[str, str],
    tampered: list[str],
    error: str | None,
    repeats: int,
) -> str:
    failed = [f for f in findings if not f.passed]
    lines = ["# Upgrade evidence", ""]
    if error:
        lines += ["**The upgrade could not be checked.** The project was left unchanged.", "", "```", error, "```"]
    elif failed:
        lines.append(f"**A person needs to look at this: {len(failed)} of {len(findings)} result(s) did not pass.**")
    else:
        lines.append(f"**{len(findings)} of {len(findings)} result(s) stayed within the maintainer's limits.**")

    if tampered:
        lines += ["", "## Protected files were edited", ""]
        lines.append("The agent changed files it must not change. The maintainer's versions were used instead:")
        lines += ["", *(f"- `{name}`" for name in tampered)]

    if findings:
        lines += ["", "## Results", ""]
        lines.append("| Calculation | Result | Before | After | Change allowed | Normal variation | Verdict |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- |")
        for f in sorted(findings, key=lambda item: item.passed):
            cells = [_cell(f.reference), _cell(f.result), *map(_number, (f.before, f.after, f.allowed, f.noise))]
            lines.append(f"| {' | '.join(cells)} | {f.verdict.value} |")

    changed = [n for n in sorted(before.keys() | after.keys()) if before.get(n) != after.get(n)]
    if changed and after:
        lines += ["", "## Packages that changed", "", "| Package | Before | After |", "| --- | --- | --- |"]
        lines += [f"| {n} | {before.get(n, '-')} | {after.get(n, '-')} |" for n in changed]

    lines += [
        "",
        "## What this does not show",
        "",
        f"Only the results listed above were checked, each {repeats} times. Anything else may have changed. "
        "This report does not say the upgrade is safe, or that the original results were right.",
        "",
    ]
    return "\n".join(lines)
