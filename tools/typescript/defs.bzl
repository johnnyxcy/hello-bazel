"""Cacheable TypeScript no-emit validation.

`ts_project` remains the compilation rule for TypeScript libraries. This macro
owns the validation-only case, where `tsc --noEmit` intentionally has no
compiler artifact that Bazel can declare as an output.
"""

load("@aspect_rules_js//js:defs.bzl", "js_run_binary")
load("@bazel_skylib//rules:build_test.bzl", "build_test")

def ts_typecheck(
        name,
        srcs,
        tsconfig,
        deps = [],
        tags = [],
        visibility = None):
    """Run the pinned TypeScript compiler and expose a Bazel test target.

    The stdout log is an intentionally empty success marker. A compiler error
    fails the generating action, while the marker gives Bazel a declared,
    remotely cacheable output for a successful no-emit check.

    Args:
        name: Name of the build target.
        srcs: First-party TypeScript source targets.
        tsconfig: TypeScript project configuration file.
        deps: npm or first-party JavaScript targets needed for resolution.
        tags: Tags applied to the build and generated test target.
        visibility: Visibility of the build target.
    """
    js_run_binary(
        name = name,
        srcs = srcs + [tsconfig] + deps,
        args = [
            "--project",
            native.package_relative_label(tsconfig).name,
            "--noEmit",
            "--pretty",
            "false",
        ],
        chdir = native.package_name(),
        mnemonic = "TypeScriptTypecheck",
        progress_message = "Type-checking %{label} with tsc",
        stdout = name + ".log",
        tags = tags,
        tool = "@npm_typescript//:tsc",
        visibility = visibility,
    )

    build_test(
        name = name + "_test",
        targets = [":" + name],
        tags = tags,
    )
