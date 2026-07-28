from __future__ import annotations

import argparse
import os
import shutil
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile

from python.runfiles import Runfiles

_NATIVE_SUFFIXES = frozenset({".dylib", ".pyd", ".pyi", ".so"})


class Arguments(argparse.Namespace):
    destination: Path
    sources: list[str]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Materialize Bazel-built native artifacts for local IDEs.",
    )
    _ = parser.add_argument("--destination", type=Path, required=True)
    _ = parser.add_argument(
        "--source",
        action="append",
        default=[],
        dest="sources",
        required=True,
    )
    return parser


def _workspace() -> Path:
    value = os.environ.get("BUILD_WORKSPACE_DIRECTORY")
    if value is None:
        raise RuntimeError("run through `bazel run //:native_ide_artifacts`")
    return Path(value).resolve()


def _safe_destination(workspace: Path, relative: Path) -> Path:
    pure = PurePosixPath(relative.as_posix())
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"destination must stay inside the workspace: {relative}")

    destination = workspace.joinpath(*pure.parts)
    _ = destination.relative_to(workspace)
    return destination


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv, namespace=Arguments())
    workspace = _workspace()
    destination = _safe_destination(workspace, args.destination)
    destination.mkdir(parents=True, exist_ok=True)

    runfiles = Runfiles.Create()
    if runfiles is None:
        raise RuntimeError("Bazel runfiles are unavailable")

    for runfile in args.sources:
        source_text = runfiles.Rlocation(runfile, source_repo="")
        if source_text is None:
            raise FileNotFoundError(f"runfile is unavailable: {runfile}")

        source = Path(source_text)
        if not source.is_file() or source.suffix not in _NATIVE_SUFFIXES:
            raise ValueError(f"not a generated native artifact: {source}")

        target = destination / source.name
        with NamedTemporaryFile(
            dir=destination,
            prefix=f".{source.name}.",
            delete=False,
        ) as temporary_file:
            temporary = Path(temporary_file.name)
        try:
            _ = shutil.copy2(source, temporary)
            _ = temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        print(target.relative_to(workspace))


if __name__ == "__main__":
    main()
