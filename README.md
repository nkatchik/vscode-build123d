# VS Code tools for build123d

Mount this repository as a project's `.vscode` directory. It supplies the
Python bootstrap, model loader, OCP viewer bridge, STEP/STL exporter, test runner
and VS Code tasks. The parent repository owns the model and its print workflow.

## Add to a project

From a repository with no existing `.vscode` directory, run

```sh
git submodule add https://github.com/nkatchik/vscode-build123d.git .vscode
git commit -m "Add the build123d VS Code tools"
```

For a project that already uses this submodule, run
`git submodule update --init --recursive` from the project root.
Open that root in VS Code. Install and enable **Python** (Microsoft) and
**OCP CAD Viewer** (Bernhard Walter) in the workspace.

## Opening the viewer

**View** uses the model configured in the parent project's `pyproject.toml`
even when the active tab is a README, settings file or the viewer itself.

If VS Code reports a missing viewer command, open **Extensions**, find
**Python** and **OCP CAD Viewer**, and select **Enable (Workspace)** for each
disabled extension. Enable **Python Environments** here too if you use it
to manage interpreter selection. If VS Code requests a reload, reload this
window. Check **Python: Select Interpreter** for the shared environment at
`~/.cache/ezbuild123d/venv/bin/python`. **OCP CAD Viewer: Open viewer** should
then be available in the Command Palette.

## Configure the parent project

Keep the model's dependencies and entry points in the parent project's
`pyproject.toml`. The viewer bridge is supplied by this submodule's
[requirements.txt](requirements.txt). Bootstrap combines the two lists
before checking or updating the shared environment.

A minimal project needs a Python file that exposes a build123d shape or a
function that returns one. For example, `design.py` could contain

```python
from build123d import Box

MODEL = Box(20, 30, 5)
```

```toml
[project]
name = "example"
version = "0.1.0"
dependencies = ["build123d==0.13.0"]

[tool.ezbuild123d]
model = "design.py"
```

The following settings are optional. These examples show how to choose
your own function names and directories.

| Setting | Example | Meaning |
| --- | --- | --- |
| `entry` | `"make_wheel"` | Model attribute or zero-argument builder in the configured file |
| `export` | `"write_drawing"` | Extra export function in the same file |
| `output_dir` | `"generated"` | Export destination, defaulting to `out` |
| `test_dir` | `"checks"` | Project test directory, defaulting to `tests` |
| `verify` | `"checks.inspect_output"` | Python module run by **Verify** with any supplied arguments |

Paths are relative to the project root. Without `entry`, the loader tries
`build_model`, `make_model`, `MODEL`, `model`, `PART` and `part` in order.
The filename stem determines the output name unless the model sets `MODEL_NAME`.

An export function receives `(directory, staged_step, shape)`. The first
argument is the model's subdirectory in the output directory. The second
is a temporary STEP path. Copy it during the call if needed. The function
can return an additional output path or `None`.

## Run

The VS Code tasks use `python3` on a POSIX host. **Bootstrap** runs on folder open
and before each task. Projects share `~/.cache/ezbuild123d/venv`, so keep
their dependency requirements compatible.

| Task | Action |
| --- | --- |
| View (default build) | Show the configured model in OCP CAD Viewer |
| Export | Write STEP and STL, then run the project's optional export function |
| Test | Run the shared tools' tests and the project's test suite |
| Verify | Run the module configured by the host project, if provided |

Run these commands from the project root. The launcher adds the submodule
to the Python search path for the child process.

```sh
python3 .vscode/system/bootstrap_env.py --check
python3 .vscode/system/bootstrap_env.py --run -m system.view_model --no-viewer
python3 .vscode/system/bootstrap_env.py --run -m system.export_model
python3 .vscode/system/bootstrap_env.py --run -m system.run_tests -v
```

For projects with a verifier, run
`python3 .vscode/system/bootstrap_env.py --run -m system.verify`.
Use `--model-only` on Export to skip the extra hook, or `--output-dir` to
override the destination. Both View and Export support `--model path/to/file.py`
to load a one-off model using the standard entry names and no project hooks.

To run only the tooling tests from this repository's own root, use
`~/.cache/ezbuild123d/venv/bin/python -m unittest discover -v`.
