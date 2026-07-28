"""Executable entry point for the Bazel compilation-database generator."""

from __future__ import annotations

from compile_commands import main

if __name__ == "__main__":
    raise SystemExit(main())
