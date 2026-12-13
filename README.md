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
Open that root in VS Code and install the recommended OCP CAD Viewer extension.

## Configure the parent project

Declare the model path relative to the project root in `pyproject.toml`.
The optional `verify` value names a Python module that implements **Verify print pack**.

```toml
[project]
name = "example"
version = "0.1.0"
dependencies = ["build123d==0.13.0", "ezdxf==1.4.4", "shapely==2.1.2"]

[project.optional-dependencies]
viewer = ["ocp-vscode>=4.3,<5"]

[tool.ezbuild123d]
model = "models/assembly.py"
verify = "tests.release"
```

The model should expose `build_model()` returning a build123d shape.
`MODEL_NAME` overrides the output filename stem. The optional
`export_print_files(directory, assembly_step, assembly)` hook receives the
print directory, a staged STEP path and the assembled shape. It returns the
path of the completed archive. Copy the staged STEP during the call if needed.

## Run

The VS Code tasks use `python3` on a POSIX host. **Bootstrap** runs on folder open
and before each task. All projects use the same interpreter under
`~/.cache/ezbuild123d/venv`. Keep their dependency requirements compatible.

| Task | Action |
| --- | --- |
| View (default build) | Load the configured model and open OCP CAD Viewer |
| Export | Write STEP and STL under `out/` and invoke the model's print hook |
| Test | Run the shared tools' tests and the parent's `tests/` suite |
| Verify print pack | Run the configured verifier against an existing export |

For the command line, run these from the parent project. The launcher adds
the submodule to the Python search path for the child process.

```sh
python3 .vscode/system/bootstrap_env.py --check
python3 .vscode/system/bootstrap_env.py --run -m system.view_model --no-viewer
python3 .vscode/system/bootstrap_env.py --run -m system.export_model --print-files
python3 .vscode/system/bootstrap_env.py --run -m system.run_tests -v
python3 .vscode/system/bootstrap_env.py --run -m system.verify_print_pack
```

Both View and Export accept `--model path/to/file.py` for one-off overrides.
To run only the tooling tests from this repository's own root, use
`~/.cache/ezbuild123d/venv/bin/python -m unittest discover -v`.
