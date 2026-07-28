from __future__ import annotations

import argparse
import shutil
from collections.abc import Sequence
from pathlib import Path, PurePosixPath


class Arguments(argparse.Namespace):
    output: Path
    files: list[list[str]]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Assemble first-party Python sources for a Pyright action.",
    )
    _ = parser.add_argument("--output", type=Path, required=True)
    _ = parser.add_argument(
        "--file",
        action="append",
        default=[],
        dest="files",
        metavar=("SOURCE", "RELATIVE_PATH"),
        nargs=2,
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv, namespace=Arguments())
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    for source_text, relative_text in args.files:
        relative = PurePosixPath(relative_text)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"invalid first-party source path: {relative_text}")

        source = Path(source_text).resolve()
        destination = output.joinpath(*relative.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        _ = shutil.copyfile(source, destination)


if __name__ == "__main__":
    main()
