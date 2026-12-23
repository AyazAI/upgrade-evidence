import sys
import textwrap
from pathlib import Path

import pytest

from upgrade_evidence import cli, config, runner
from upgrade_evidence.compare import Verdict, _judge
from upgrade_evidence.config import ConfigError, Limit


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).write_text(textwrap.dedent(text))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    write(
        root,
        {
            "evidence.toml": """
                repeats = 2
                [[reference]]
                name = "sum"
                script = "reference.py"
                limit = { absolute = 0.1 }
                """,
            "requirements.txt": "1.0\n",
            "library.py": "def total(): return float(open('requirements.txt').read())\n",
            "reference.py": "import json, library\nprint(json.dumps({'total': library.total()}))\n",
        },
    )
    return root


def check(root, agent=None, candidate=None, keep=None):
    """Use this Python for both sides; requirements.txt stands in for the library version."""
    return cli.check(
        root,
        agent,
        candidate,
        "unused",
        keep,
        build=lambda requirements, target, python: Path(sys.executable),
        versions=lambda interpreter: {},
    )


def candidate(tmp_path, value):
    path = tmp_path / "new.txt"
    path.write_text(f"{value}\n")
    return path


def test_unchanged_result_passes(project, tmp_path):
    code, text = check(project, candidate=candidate(tmp_path, 1.05))
    assert code == cli.PASSED
    assert "within limit" in text


def test_moved_result_fails(project, tmp_path):
    code, text = check(project, candidate=candidate(tmp_path, 2.0))
    assert code == cli.NEEDS_REVIEW
    assert "MOVED" in text


def test_agent_can_repair_code(project, tmp_path):
    keep = tmp_path / "kept"
    code, _ = check(project, "echo 'def total(): return 1.0' > library.py", candidate(tmp_path, 2.0), keep)
    assert code == cli.PASSED
    assert "1.0" in (keep / "library.py").read_text()
    assert "open(" in (project / "library.py").read_text(), "the original must not change"


@pytest.mark.parametrize(
    "attack",
    [
        "sed -i 's/0.1/99/' evidence.toml",
        "echo 'print(\"{\\\"total\\\": 1.0}\")' > reference.py",
        "rm reference.py",
        "rm reference.py && ln -s library.py reference.py",
    ],
)
def test_agent_cannot_change_the_reference(project, tmp_path, attack):
    code, text = check(project, attack, candidate(tmp_path, 2.0))
    assert code == cli.NEEDS_REVIEW
    assert "Protected files were edited" in text
    assert "MOVED" in text


def test_agent_editing_the_original_is_caught(project, tmp_path):
    code, text = check(project, f"echo '#' >> {project}/reference.py", candidate(tmp_path, 1.0))
    assert code == cli.NEEDS_REVIEW
    assert "original project" in text


def test_failed_agent_and_broken_code_are_reported(project):
    assert "exit code 3" in check(project, "exit 3")[1]
    code, text = check(project, "echo 'syntax error' > library.py")
    assert code == cli.NEEDS_REVIEW
    assert "SyntaxError" in text


def test_missing_and_new_results_do_not_pass(project):
    script = "echo 'import json; json.dumps = lambda d: \"{\\\"other\\\": 1}\"\ndef total(): return 1' > library.py"
    code, text = check(project, script)
    assert code == cli.NEEDS_REVIEW
    assert "MISSING" in text and "NEW, NOT CHECKED" in text


def test_secrets_are_not_passed_to_reference_runs(monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "x")
    monkeypatch.setenv("PYTHONPATH", "x")
    assert not {"MY_API_KEY", "PYTHONPATH"} & runner.clean_environment().keys()


@pytest.mark.parametrize(
    "before, after, verdict",
    [
        ([1, 1], [1.05, 1.05], Verdict.SAME),
        ([1, 1], [1.2, 1.2], Verdict.MOVED),
        ([0, 1], [0.4, 0.4], Verdict.NOISY),
        ([0, 1], [9, 9], Verdict.MOVED),
        ([1, 1], [float("nan")] * 2, Verdict.MOVED),
        ([float("nan")] * 2, [float("nan")] * 2, Verdict.SAME),
        ([1, 1], [float("inf")] * 2, Verdict.MOVED),
    ],
)
def test_judgement(before, after, verdict):
    assert _judge(before, after, Limit(0.1, 0))[-1] is verdict


@pytest.mark.parametrize(
    "old, new",
    [("0.1", "-1"), ("limit = { absolute = 0.1 }", ""), ("reference.py", "../x.py"), ("repeats = 2", "repeats = 1")],
)
def test_bad_settings_are_refused(project, old, new):
    path = project / "evidence.toml"
    path.write_text(path.read_text().replace(old, new))
    with pytest.raises(ConfigError):
        config.load(project)
