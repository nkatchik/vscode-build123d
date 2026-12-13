"""Run the host project's verification module with its own command-line arguments."""
import runpy

from .project import ProjectError, settings


def main():
    try:
        module = settings("verify")["verify"]
    except ProjectError as exc:
        raise SystemExit(str(exc)) from exc
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
