# Proposed `mas` architecture mapping

## Final ownership

```text
pyproject.toml ──uv──> uv.lock ───────────────┐
                                              │
package.json ──pnpm──> pnpm-lock.yaml ────────┤
                                              v
Python sources ───────────────────────────> Bazel graph
C++ sources ──────────────────────────────>   │
TypeScript sources ───────────────────────>   ├─ tests/lints/typechecks
                                              ├─ native extensions
                                              ├─ JS bundles
                                              └─ wheel/release artifacts
```

Resolvers are allowed to update lockfiles. They do not define CI execution
environments. Bazel owns the Python and Node toolchains and materializes all
build/test environments from declared targets. Native C++ uses the compiler in
the supported developer/CI image so cold builds do not download a 1.45 GB LLVM
distribution.

## Scratch-to-`mas` target mapping

| Scratch | Intended `mas` shape |
| --- | --- |
| `//hello_bazel` | `//mas/plot:plot`, `//mas/ui:ui`, and one target per other top package |
| `//hello_bazel/__tests__:tests` | package-local `__tests__` suites using `py_pytest_test` |
| package-local `:ruff` | Ruff aspect/test attached to that package's `py_library` |
| package-local `:pyright` | first-party Pyright check/test attached to the same boundary |
| `//cxx/libcalc` | native `cc_library` targets below `//cxx/...` |
| package-local `:clang_format` / `:clang_tidy` | explicit-source formatting and compile-aware static analysis |
| `//hello_bazel:_libcxx/_libcalc` | pybind extension target placed at its final Python import path |
| `//hello_bazel:_libcxx/_libcalc.pyi` | stub generated from the built extension by `pybind11-stubgen` |
| `//js/hello:lib` | an output-producing `ts_project` per reusable TypeScript library |
| `//js/hello:typecheck_test` | package-local no-emit `tsc` validation |
| `//js/app:build` | `mas.ui`/widget Vite output trees |
| `//release:wheel` | the existing Python distribution, with native and JS artifacts as direct deps |

Top-level package targets should not use a single repository-wide Python
`filegroup`. Each target declares only its sources, data, third-party packages,
and first-party deps. That target structure is the affected-target algorithm.

## C++ end state

First-party libraries, GoogleTest tests, benchmarks, and pybind modules become
native Bazel targets. CMake may coexist only during a bounded migration phase;
it is removed from the final developer and CI workflows.

Wrapping the whole first-party CMake project in `rules_foreign_cc` would make
the CMake invocation one coarse action. Bazel could cache that action, but it
would not see individual compile/test edges and would retain duplicate build
metadata. The scratch therefore demonstrates the final native shape directly.

Formatting is an explicit-source test per Bazel package. clang-tidy runs on
real C++ translation units with flags reconstructed from their `CcInfo`;
header-only libraries are analyzed through the binding, example, and test
translation units that consume them.

`rules_foreign_cc` remains reasonable for a third-party CMake project when:

1. the source is externally owned;
2. no supported Bazel package/definition exists;
3. its version and configure flags are pinned; and
4. it is exposed behind a small Bazel target boundary.

## Python end state

`uv` remains the dependency solver. The checked-in `uv.lock` is consumed by the
rules_py module extension. Python interpreters and wheels are selected for the
target platform; a `py_binary` or `py_pytest_test` receives a target-specific
venv.

The scratch pins upstream `pybind11-stubgen` as a build-only dependency. The
owned `pybind_extension_with_stub` rule also accepts a different stubgen
adapter executable. The `mas` migration can provide a thin adapter over the
existing `scripts.python.pybind_stubgen` vendored implementation without
changing the native build rule or its cache boundary.

Ruff is a native binary supplied by `rules_lint`. Pyright is a Node binary from
the pnpm lock and is driven by the first-party rule in
`tools/lint/pyright.bzl`. That rule:

- reads rules_py's public `PyInfo` provider from declared Python targets;
- supplies transitive sources and import roots;
- extends the repository Pyright policy without checking the entire repo; and
- produces a cached report exposed through a normal Bazel build test.

The custom rule uses no private ruleset APIs and should be treated as owned
build infrastructure until rules_lint offers a maintained Pyright integration.

Reusable TypeScript libraries use `ts_project` for cacheable JavaScript and
declaration outputs. Validation-only projects use the first-party
`tools/typescript:ts_typecheck` macro, which runs the pinned compiler through
`rules_js` and captures stdout as a declared success marker. This avoids
patching either ruleset while preserving a normal Bazel action/test boundary
for `tsc --noEmit`.

## IDE boundary

IDE artifacts are projections of the graph, never build inputs:

- `bazel run //:venv` links the complete rules_py runfiles tree, with the
  interpreter at `.bazel-venv/_main/.ide_venv/bin/python`;
- `bazel run //:native_ide_artifacts` materializes the Bazel-built extension
  and generated stub into the ignored source package for editor resolution;
- `pyrightconfig.json` selects that nested venv for direct/editor checks, while
  Bazel Pyright actions extend `pyrightconfig.base.json` with target-specific
  dependency paths;
- `bazel run //:refresh_compile_commands` writes a clangd database for
  first-party sources and headers using the repository-owned aquery parser in
  `tools/compile_commands`; compiler and dependency paths are normalized away
  from Bazel's transient execroot symlink forest, the command uses the matching
  host Clang driver, and that suite's clangd is projected to the ignored,
  configuration-independent `.bazel-ide/clangd` path;
- a developer may materialize pnpm `node_modules` for tsserver;
- generated `.pyi` files belong in the pybind target/wheel dependency graph,
  never as checked-in source files.

This keeps editor performance practical without allowing `.bazel-ide`,
`.bazel-venv`, `compile_commands.json`, or source-tree `node_modules` to
influence CI actions.

## Suggested migration order

1. Introduce Bzlmod, pinned language runtimes, cache configuration, and native
   targets for two representative Python packages.
2. Add package-local Ruff, Pyright, and pytest targets; keep existing commands
   as compatibility wrappers that invoke Bazel.
3. Port one C++ library, its tests, and one pybind module natively.
4. Port TypeScript project-reference packages and the JS artifacts consumed by
   Python packaging.
5. Build and validate the wheel solely from Bazel.
6. Move remaining packages, then delete CMake-first-party and `uv sync` build
   paths.
7. Make compatibility wrappers optional and eventually remove them.

The gate between each stage is equivalence of tests, artifacts, import layout,
and supported platforms—not merely that a new target compiles.
