# Upgrade evidence

Shows whether a dependency upgrade changed your scientific results.

You choose a few calculations and how far each result may move. An upgrade is made, by an AI agent, a bot or you. This tool runs the calculations before and after, compares the numbers with plain arithmetic, and reports every result that moved. You decide whether to merge.

**This is an early prototype.** It works on the example below. It has not been tried on a real research package.

## Example

In Scikit-Learn 0.22 the default `gamma` of `SVC` changed. Version 0.21 warned about it; the upgraded code runs without an error. The digits example trains the same classifier on both versions:

| Calculation | Result | Before | After | Change allowed | Normal variation | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Handwritten digits classifier | accuracy | 0.233593 | 0.987764 | 0.01 | 0 | MOVED |

The new number is better here. The point is that it changed, and someone should know.

    pip install .
    upgrade-evidence examples/svm-digits \
      --candidate examples/svm-digits/requirements-new.txt --python 3.7

It needs [uv](https://docs.astral.sh/uv/). These old versions also need Python 3.7, which recent uv releases no longer download, so give `--python` the path to your own copy.

## Use it on your project

1. Write a script that prints one line of JSON, such as `{"accuracy": 0.93}`.
2. Add an `evidence.toml`:

       requirements = "requirements.txt"
       repeats = 3
       protected = ["data/expected"]      # optional extra files the agent may not edit

       [[reference]]
       name = "Main model"
       script = "reference.py"
       limit = { absolute = 0.01 }        # or relative = 0.001; the larger one applies

3. Run it with an upgraded requirements file (`--candidate`), an upgrade command (`--agent`), or both.

Exit codes: 0 every result passed, 1 a person needs to look, 2 the current project could not be measured.

## Use it on GitHub

    - uses: actions/checkout@v4
    - uses: AyazAI/upgrade-evidence@main
      with:
        candidate: requirements-new.txt

The report appears in the job summary, and the job fails if a result moved. [This workflow](.github/workflows/test.yml) is set up to run the digits example that way. The action's script has been run on a local machine, but not yet on a GitHub runner.

## How the agent is kept away from the reference

- The baseline is measured before the agent runs.
- The agent works in a copy. `evidence.toml`, the reference scripts and anything in `protected` are put back afterwards, and any edit to them fails the check.
- Reference runs do not receive environment variables that look like secrets.

## Limits

- The agent is not sandboxed. It runs with your permissions, so use a disposable machine such as a GitHub runner.
- An agent can still change a result through the project's own code. The report shows numbers, so a person must read the code changes too.
- Only results you list are checked. A pass does not mean the upgrade is safe.
- Python projects with a requirements file only. It does not open pull requests yet.

## Licence

MIT
