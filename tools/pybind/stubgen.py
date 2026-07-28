from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import pybind11_stubgen


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run pybind11-stubgen for one Bazel-built extension.",
    )
    _ = parser.add_argument("--extension", type=Path, required=True)
    _ = parser.add_argument("--module-name", required=True)
    _ = parser.add_argument("--output", type=Path, required=True)
    _ = parser.add_argument("stubgen_args", nargs=argparse.REMAINDER)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    extension = args.extension.resolve()
    output = args.output.resolve()
    stubgen_args = list(args.stubgen_args)
    if stubgen_args[:1] == ["--"]:
        stubgen_args = stubgen_args[1:]

    if not extension.is_file():
        raise FileNotFoundError(f"pybind extension does not exist: {extension}")
    if extension.stem != args.module_name:
        raise ValueError(
            f"extension basename {extension.stem!r} does not match "
            f"module {args.module_name!r}"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(extension.parent))
    pybind11_stubgen.main(
        [
            args.module_name,
            "--output-dir",
            str(output.parent),
            *stubgen_args,
        ]
    )

    generated = output.parent / f"{args.module_name}.pyi"
    if generated != output or not generated.is_file():
        raise FileNotFoundError(
            f"stubgen did not produce the declared Bazel output: {output}"
        )


if __name__ == "__main__":
    main()
