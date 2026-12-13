# VS Code tasks for build123d

This repository supplies the `.vscode` directory for a build123d project.
The parent project owns the CAD model, bootstrap script and Python commands.
Every task runs from the parent project's root.

## Add to a project

From a repository with no existing `.vscode` directory, run

```sh
git submodule add https://github.com/nkatchik/vscode-build123d.git .vscode
git commit -m "Add the build123d VS Code tasks"
```

For a project that already uses this submodule, run
`git submodule update --init --recursive` before opening the project in VS Code.

## Parent project requirements

The task definitions use a POSIX shell environment with `python3` on the path.
The **Bootstrap** task runs `python3 system/bootstrap_env.py` on folder open
and before the other tasks. It must prepare the shared interpreter at
`~/.cache/ezbuild123d/venv/bin/python`. Install the recommended OCP CAD Viewer
extension to use **View**.

| Task | Command run by the shared interpreter |
| --- | --- |
| View (default build) | `-m system.view_model --viewer-timeout 10` |
| Export | `-m system.export_model --print-files --output-dir out` |
| Test | `-m unittest discover -v` |
| Verify print pack | `-m system.verify_print_pack` |

The parent project selects its default model and implements the verification
command. Run **Export** before **Verify print pack**.
