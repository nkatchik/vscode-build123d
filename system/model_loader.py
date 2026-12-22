from __future__ import annotations

import hashlib
import importlib.util
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from . import project


class ModelLoadError(RuntimeError):
    pass


MODEL_BUILDER_NAMES = ("build_model", "make_model")
MODEL_VALUE_NAMES = ("MODEL", "model", "PART", "part")


@dataclass(frozen=True)
class LoadedModel:
    path: Path
    name: str
    part: Any
    output_dir: Path
    module: ModuleType
    export_name: str | None
    publish_name: str | None = None

    @property
    def export_hook(self) -> Callable[[Path, Path, Any], Path | None] | None:
        return self._callback(self.export_name)

    @property
    def publisher(self) -> Callable[[Path, Path, Path, Any], Path | None] | None:
        return self._callback(self.publish_name)

    def _callback(self, name):
        """Only Export needs to resolve the project's optional callback."""
        if name is None:
            return None
        hook = getattr(self.module, name, None)
        if not callable(hook):
            raise ModelLoadError(f"{self.path} must define a callable {name!r}.")
        return hook


def load_model(path: Path | None = None) -> LoadedModel:
    """Load the configured project model or an explicit command-line override."""
    # A one-off file can belong to a different project. Do not bind the
    # configured entry point or export hook to it.
    config = {}
    if path is None:
        config = project.settings("model", optional=("entry", "export", "publish", "output_dir"))
        if "publish" in config and "export" in config:
            raise ModelLoadError("Choose either publish or export, not both.")
        path = project.ROOT / config["model"]
    model_path = path.expanduser().resolve()
    if not model_path.is_file():
        raise ModelLoadError(f"Model file does not exist: {model_path}")
    if model_path.suffix.lower() != ".py":
        raise ModelLoadError(f"Model file must be a Python .py file: {model_path}")

    module = _load_module(model_path)
    name = str(getattr(module, "MODEL_NAME", model_path.stem))
    return LoadedModel(
        path=model_path,
        name=name,
        part=_find_part(module, config.get("entry")),
        output_dir=project.ROOT / config.get("output_dir", "out"),
        module=module,
        export_name=config.get("export"),
        publish_name=config.get("publish"),
    )


def _load_module(path: Path) -> ModuleType:
    digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()
    module_name = f"_build123d_model_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ModelLoadError(f"Could not load Python model file: {path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module

    added_to_path = False
    path_parent = str(path.parent)
    if path_parent not in sys.path:
        sys.path.insert(0, path_parent)
        added_to_path = True

    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise ModelLoadError(
            f"Could not execute Python model file: {path}\n{type(exc).__name__}: {exc}"
        ) from exc
    finally:
        if added_to_path:
            sys.path.remove(path_parent)

    return module


def _find_part(module: ModuleType, entry: str | None = None) -> Any:
    if entry is not None:
        if not hasattr(module, entry):
            raise ModelLoadError(f"{module.__file__} has no model entry {entry!r}.")
        value = getattr(module, entry)
        return _validate_part(value() if callable(value) else value, entry)

    for name in MODEL_BUILDER_NAMES:
        builder = getattr(module, name, None)
        if callable(builder):
            part = builder()
            return _validate_part(part, f"{name}()")

    for name in MODEL_VALUE_NAMES:
        if hasattr(module, name):
            part = getattr(module, name)
            if callable(part):
                part = part()
            return _validate_part(part, name)

    raise ModelLoadError(
        "Model file must define build_model(), make_model(), MODEL, model, PART, or part."
    )


def _validate_part(part: Any, source: str) -> Any:
    if part is None:
        raise ModelLoadError(f"{source} returned None")

    if not _is_shape_like(part):
        raise ModelLoadError(
            f"{source} did not provide a build123d shape-like object: {type(part).__name__}"
        )

    return part


def _is_shape_like(part: Any) -> bool:
    try:
        from build123d.topology.shape_core import Shape
    except ImportError:
        Shape = None

    if Shape is not None and isinstance(part, Shape):
        return True

    return hasattr(part, "wrapped") and callable(getattr(part, "show_topology", None))
