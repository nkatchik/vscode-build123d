"""Run the host project's print-pack verifier with its own command-line arguments."""
import runpy

from .project import ProjectError, setting


def main():
    try:
        module = setting("verify")
    except ProjectError as exc:
        raise SystemExit(str(exc)) from exc
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
