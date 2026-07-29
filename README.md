# Full Bazel scratch for `mas`

This repository is an executable architecture scratch for the proposed final
build shape of the `mas` library: Bazel is the build, test, lint, type-check,
and packaging entry point across Python, C++, and TypeScript.

The important ownership boundary is explicit:

- `uv` resolves Python dependencies and writes `uv.lock`.
- `pnpm` resolves JavaScript dependencies and writes `pnpm-lock.yaml`.
- Bazel consumes both locks, provisions pinned Python and Node toolchains,
  invokes the supported host C++ compiler, builds every artifact, and decides
  what is affected through declared target edges.
- First-party C++ is native Bazel only. There is no parallel CMake build.

`aspect_rules_py` is pinned to `2.0.0-alpha.5` in this scratch because its
current uv, pytest, and IDE-venv APIs represent the intended final interface.
That prerelease is an explicit adoption risk and should be re-evaluated before
the `mas` migration is accepted.

## What the graph demonstrates

| Concern | Representative target |
| --- | --- |
| Python top-package cache boundary | `//hello_bazel` |
| Hermetic pytest | `//hello_bazel/__tests__:tests` |
| Ruff as a cached lint action/test | `//hello_bazel:ruff` |
| Pyright with transitive Bazel imports | `//hello_bazel:pyright` |
| Package-local Starlark formatting | `//hello_bazel:buildifier_check` |
| Native C++ library/test | `//cxx/libcalc`, `//cxx/libcalc/tests:tests` |
| pybind11 extension | `//hello_bazel:_libcxx/_libcalc` |
| Generated native stub | `//hello_bazel:_libcxx/_libcalc.pyi` |
| TypeScript library compile | `//js/hello:lib` |
| TypeScript typecheck | `//js/hello:typecheck_test`, `//js/app:typecheck_test` |
| Vitest | `//js/hello:test` |
| Vite bundle | `//js/app:build` |
| Cross-language wheel | `//release:wheel` |
| Python IDE venv | `//:venv` |
| Native IDE projection | `//:native_ide_artifacts` |
| clangd database | `//:refresh_compile_commands` |
| C++ format/static analysis | `//cxx/libcalc/tests:clang_format`, `//cxx/libcalc/tests:clang_tidy` |

The root `hello_bazel` package depends on a pybind11 extension at
`hello_bazel/_libcxx` and a Vite tree artifact at `hello_bazel/_distjs`.
`pybind_extension_with_stub` builds the native module and then runs the locked
`pybind11-stubgen` tool as a second cached Bazel action. No generated `.pyi` or
native library is checked in. The pytest target verifies the extension, stub,
and frontend package data, and the wheel packages those final paths.

## Try it

Use Bazelisk so `.bazelversion` selects the same official Bazel distribution
as CI. Do not regenerate `MODULE.bazel.lock` with Homebrew's repackaged `bazel`
formula: despite reporting the same version, it can produce a different module
extension digest.

Run the same graph CI runs:

```sh
bazel test --config=ci //...
bazel build --config=ci --config=release //release:wheel
```

Run one top package while iterating:

```sh
bazel test \
  //hello_bazel:ruff \
  //hello_bazel:pyright \
  //hello_bazel:buildifier_check \
  //hello_bazel/__tests__:tests
```

The supported developer image must provide one matching LLVM suite containing
`clang++`, `clang-format`, `clang-tidy`, and `clangd`. Put its `bin` directory
on `PATH`, or set `CLANG_TOOLS_ROOT` to the LLVM installation prefix. Bazel
resolves the suite through `@local_clang_tools`; the selected lint executables
are declared and content-hashed inputs to cached actions. Run:

```sh
bazel test //cxx/libcalc/tests:clang_format //cxx/libcalc/tests:clang_tidy
bazel run //:format_cxx
```

The format target checks package-owned files; the tidy target checks selected
translation units and first-party headers in their declared dependency closure.
The run target is the source-mutating repository-wide formatter for developer
use.

Run applications and frontend development:

```sh
bazel run //hello_bazel:hello
bazel run //cxx/calculator
bazel run //js/app:dev
```

Generate IDE state:

```sh
# Creates a stable runfiles-tree link containing the IDE venv.
bazel run //:venv

# Copies the Bazel-built `.pyi` and platform extension into the ignored source
# package so source-tree Pyright and direct scripts see the same artifacts.
bazel run //:native_ide_artifacts

# Writes location-stable first-party source/header commands using the matching
# Clang driver and projects clangd to the stable ignored .bazel-ide directory.
bazel run //:refresh_compile_commands

# Optional: source-tree node_modules for tsserver/editor plugins only.
bazel run @pnpm//:pnpm -- --dir="$PWD" install --frozen-lockfile
```

Bazel's venv is intentionally nested at
`.bazel-venv/_main/.ide_venv`; linking only that inner directory would break
the relative runfiles paths in its `.pth` file. The checked-in VS Code settings
select its `bin/python`, and `pyrightconfig.json` selects the same environment
through `venvPath` plus `venv`. To reproduce the editor's repository-wide
analysis with the locked Pyright binary, run:

```sh
bazel run //tools/lint:pyright -- --project pyrightconfig.json
```

Native extension imports are typed from Bazel-generated `.pyi` files, so the
editor policy disables only `reportMissingModuleSource`; unresolved imports
remain errors. The source-tree `.pyi` and native library are ignored IDE
projections and are never inputs to Bazel actions. Bazel actions likewise do
not read `.bazel-venv` or `node_modules`.

## Dependency workflow

Python dependency edits happen in `pyproject.toml`, followed by:

```sh
bazel run @uv -- lock
```

Do not run `uv sync` for this Bazel workflow. `rules_py` reads `uv.lock`,
downloads/builds the selected wheels as Bazel actions, and assembles a small
venv per Python binary or test. `//:venv` is a deliberately broader IDE-only
environment built from the same targets and lock.

JavaScript dependency edits happen in the relevant `package.json`, followed by:

```sh
bazel run @pnpm//:pnpm -- --dir="$PWD" install --lockfile-only
```

`npm_translate_lock` then maps the checked-in pnpm lock to lazy Bazel package
targets. A normal pnpm install is optional for editors; it is not a CI build
input.

## Why `bazel test //...` can still be the CI command

The workspace does not compute a hand-maintained list of changed files.
`//...` analyzes the declared graph, while Bazel's action cache and test-result
cache decide what executes. With a persistent disk or remote cache, an
unaffected Ruff action, Pyright action, compile, Vite bundle, or pytest target
is a cache hit.

The selected Python granularity is one lint/typecheck/test target per top
package. A change under `hello_bazel` invalidates its own checks and true
reverse dependencies such as the Python CLI and wheel. It does not invalidate
independent packages merely because they share a repository. Pytest caches at
the `py_pytest_test` target boundary; particularly large packages can split
their tests into smaller semantic suites later without changing the model.

See [the architecture mapping](docs/architecture.md) and
[cache/CI policy](docs/cache-policy.md) for the proposed `mas` translation.

## Deliberate exclusions

- No first-party CMake targets and no `rules_foreign_cc` wrapper. During a real
  migration, `rules_foreign_cc` is acceptable only as a temporary boundary for
  an external dependency that has no maintainable native Bazel definition.
- No `uv sync` in bootstrap or CI.
- No manually implemented affected-file algorithm.
- No multi-gigabyte compiler download on every cold macOS CI worker. Native
  builds use the compiler in the supported developer/CI image; a pinned
  compiler image can be added later if cross-machine binary identity becomes
  more valuable than cold-start cost.
- No remote-cache credentials in the repository. CI accepts provider-neutral
  variables, and local credentials belong in `bazelrc/user.bazelrc`.
