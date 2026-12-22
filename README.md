# VS Code tools for build123d

Mount this repository as a project's `.vscode` directory. It supplies the
Python bootstrap, model loader, local CAD viewer, STEP/STL exporter, test runner
and VS Code tasks. The parent repository owns the model and its print workflow.

## Add to a project

From a repository with no existing `.vscode` directory, run

```sh
git submodule add https://github.com/nkatchik/vscode-build123d.git .vscode
git commit -m "Add the build123d VS Code tools"
```

For a project that already uses this submodule, run
`git submodule update --init --recursive` from the project root.
Open the parent folder in VS Code Desktop with the integrated browser available.
The task uses the built-in browser command and its URL reuse option, tested on VS Code 1.150.
The optional **Tasks** extension adds buttons to the status bar. The default
build shortcut also runs **View**.

## Opening the viewer

Run **View** from any tab. [Yet Another CAD Viewer](https://github.com/yeicor-3d/yet-another-cad-viewer)
opens beside the code. Run **View** again after an edit to update the same
tab. The task waits for the browser to load the scene. VS Code needs no
Python or OCP editor extensions. This preview does not provide a Python debugger.

- Use the bottom corner arrows to open the sidebars in a narrow editor.
- Click a name to expand its row. Use the checkbox on the right to show or
  hide a whole assembly or an individual part. To inspect one part, uncheck
  its group and check just that part. A dash indicates a partly visible group.
- Expand a group for **Faces**, **Edges** and **Vertices**. New solids start
  with faces only. A shape with no faces starts with its edges or points.
  Blue means on. A dashed outline means only some parts have that layer on.
  Click a mixed setting to enable it across the group.
- Layer changes leave hidden siblings alone while other parts are visible.
  If the whole group is hidden, selecting a layer brings it back in that mode.
  Search narrows both layer and visibility changes to matching parts.
- Expand a part to adjust its own layers, opacity, explosion or clipping.
  Its checkbox remembers its layers. The explosion slider illustrates
  separation and does not simulate an assembly path.
- Turn on selection in **Tools** to inspect faces, edges and vertices.
  Measurements use the displayed mesh in millimetres. Check critical fits
  against the original CAD geometry, especially on curved surfaces.

The task uses the viewer bundled with `yacv-server` and prepares a separate
GLB for each part using `ocp-tessellate`. The local preview keeps the scene
in memory, independent of Export. The hidden **Prepare viewer** task starts
one loopback server per checkout. Closing the last viewer tab lets it stop
after 90 seconds. The task uses a one-time redirect from
`127.0.0.1:39391/ezbuild123d` to the checkout’s port because VS Code takes
literal command inputs. The redirect serves no geometry. The private control
socket and log live under `~/.cache/ezbuild123d`.

If the integrated browser cannot open, run the command below and open its
printed URL in a browser. Leave the tab open across builds.

```sh
python3 .vscode/system/bootstrap_env.py --run -m system.view_model
```

Use `--port NUMBER` to choose the local YACV port before starting a session.
An existing session uses its original port. Use `--no-viewer` for a headless build.

## Configure the parent project

Keep the model's dependencies and entry points in the parent project's
`pyproject.toml`. The viewer is supplied by this submodule's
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
| `publish` | `"publish_release"` | Project function that publishes all outputs together |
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

For a project with its own release transaction, set `publish` and omit
`export`. The publisher receives `(directory, staged_step, staged_stl, shape)`.
It owns publication of both files into `directory.parent` under their original
names, along with any other project assets. It can return an additional output
path or `None`. Both staged files are temporary. The tools make no further
replacements after the publisher returns. With no publisher, a failed file
replacement or extra export rolls back the model pair.

## Run

The VS Code tasks use `python3` on a POSIX host. **Bootstrap** runs on folder open
and before each task. Projects share `~/.cache/ezbuild123d/venv`, so keep
their dependency requirements compatible.

| Task | Action |
| --- | --- |
| View (default build) | Open or refresh the configured model in the integrated browser |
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
