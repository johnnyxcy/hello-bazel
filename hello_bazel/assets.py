from __future__ import annotations

from importlib.resources import files
from importlib.resources.abc import Traversable


def ui_asset_dir() -> Traversable:
    """Return the Bazel-built UI bundle packaged with :mod:`hello_bazel`."""
    return files("hello_bazel").joinpath("_distjs")
