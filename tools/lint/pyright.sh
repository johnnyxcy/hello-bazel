#!/usr/bin/env bash

set -euo pipefail

readonly pyright_bin="$1"
shift

readonly launcher_dir="$(cd "$(dirname "$0")" && pwd -P)"
readonly launcher_name="$(basename "$0")"
readonly runfiles_manifest="${launcher_dir}/${launcher_name}.runfiles_manifest"

if [[ -z "${BUILD_WORKSPACE_DIRECTORY:-}" ]]; then
  echo "Run this CLI through: bazel run //tools/lint:pyright -- [pyright args]" >&2
  exit 2
fi

if [[ ! -f "${runfiles_manifest}" ]]; then
  echo "Could not locate the Bazel runfiles manifest for Pyright" >&2
  exit 2
fi

# The npm-generated Pyright launcher is nested inside this shell target's
# runfiles tree. Point it at the outer manifest before changing directories so
# rules_js can resolve Node and the npm package from that complete tree.
export RUNFILES_MANIFEST_FILE="${runfiles_manifest}"

cd "${BUILD_WORKSPACE_DIRECTORY}"

if [[ ! -f ".bazel-venv/_main/.ide_venv/pyvenv.cfg" ]]; then
  echo "Python IDE environment is missing; run: bazel run //:venv" >&2
  exit 2
fi

export BAZEL_BINDIR=.
exec "${pyright_bin}" "$@"
