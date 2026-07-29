# Cache and CI policy

## Cache layers

| Layer | Stores | Sharing policy |
| --- | --- | --- |
| Repository cache | downloaded Bazel modules, interpreters, wheels, npm archives | persistent locally and in CI |
| Action cache/CAS | compiles, venv assembly, lint/typecheck reports, JS bundles, wheel actions | disk cache locally; remote cache when available |
| Test-result cache | pytest, GoogleTest, Vitest, lint tests | same platform/config only |

The GitHub workflow always has the setup-bazel disk and repository caches. It
can additionally use a remote cache through:

- repository variable `BAZEL_REMOTE_CACHE`, containing the endpoint; and
- secret `BAZEL_REMOTE_HEADER`, containing a complete provider header such as
  `x-buildbuddy-api-key=...`.

Secrets are never written to a tracked bazelrc. A local example lives at
`bazelrc/remote.example.bazelrc`.

## What forms a cache key

Bazel hashes declared inputs, the action command, environment allowed into the
action, toolchains, platform constraints, and relevant build settings. This
scratch pins Bazel, Python, uv, Node, pnpm, rule modules, `uv.lock`, and
`pnpm-lock.yaml`. Native compilation uses the compiler supplied by the local
developer or CI image: the official hermetic macOS LLVM archive is roughly
1.45 GB compressed, which is a poor cold-CI default for this repository.
CI hashes the compiler version into both its persistent disk-cache namespace
and `MAS_CXX_TOOLCHAIN_FINGERPRINT` action environment, so a runner image
upgrade cannot reuse native actions from the prior compiler. Pinning a compiler
image remains an optional hardening step if byte-for-byte toolchain identity
later outweighs its cold-start cost.

The matching host LLVM suite is resolved as one unit. clang-format and
clang-tidy are separately declared executable inputs, so their content hashes
invalidate only their lint actions rather than the native compile graph. The
matching clang++ driver and clangd are IDE projection inputs and do not affect
CI compilation actions.

Notable boundaries:

- A Ruff action reads only a target's direct Python sources and Ruff config.
- A Pyright action reads direct sources, declared transitive Python sources,
  import roots, the Pyright config, and the locked Pyright executable.
- A Buildifier test reads only the Starlark files in its Bazel package.
- A clang-format test reads only the C/C++ files in its Bazel package and the
  shared format configuration.
- A clang-tidy action reads a target's translation unit, declared C++ headers
  and dependencies, real Bazel compile flags, shared configuration, and the
  selected host Clang executable.
- A pytest result reads its test sources and complete runfiles/venv closure.
- C++ compiles are individual native Bazel actions; they are not hidden behind
  a CMake configure/build action.
- Vite, output-producing `ts_project`, and repository-owned no-emit TypeScript
  actions read only package sources and linked npm targets selected from the
  pnpm lock.
- The wheel depends directly on Python sources, the extension, and the Vite
  output tree.

Changing a global configuration or lockfile can correctly invalidate many
actions. That is not an affected-target bug: the declared execution
environment changed.

## Platform and configuration separation

Never share native outputs blindly across incompatible platforms. OS, CPU,
Python ABI, compiler toolchain, compilation mode, and relevant flags are part
of the Bazel configuration and therefore segregate cache entries.

Use:

```sh
bazel test --config=ci //...
bazel build --config=ci --config=release //release:wheel
```

Release stamping is disabled by default. Timestamps or source revisions should
be added only in a final publishing action; stamping lower-level targets
destroys otherwise reusable cache entries.

## Pytest granularity

Bazel caches a `py_pytest_test` result as one unit. Start with one or a few
semantic test targets per top-level package. Split a target when its duration,
flake isolation, or invalidation fan-out justifies the extra BUILD metadata.
Avoid one rule per test function and avoid one repository-wide pytest target.

## CI behavior

CI intentionally runs `//...`. This avoids a second dependency algorithm that
can drift from BUILD files. On a warm cache, Bazel still performs loading and
analysis but downloads or executes only missed outputs. If analysis becomes a
measured bottleneck, use target patterns or query packages—not file-extension
heuristics—as the next optimization.

Remote execution is a separate decision from remote caching. Adopt it only
after actions are hermetic on all supported platforms. This scratch configures
remote caching but does not assume a remote executor. The local Clang analysis
repository is suitable for local execution plus remote caching; switch it to a
hermetic LLVM toolchain before enabling remote execution.
