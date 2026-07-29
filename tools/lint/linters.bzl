"""Shared lint aspects and test factories.

Every Python package owns explicit Ruff and Pyright tests, while every C++
package owns explicit clang-format and clang-tidy tests. Bazel keys them by
declared sources and dependency closures, which is the affected-target boundary
used by this scratch.
"""

load("@aspect_rules_lint//format:defs.bzl", _format_test = "format_test")
load("@aspect_rules_lint//lint:clang_tidy.bzl", "lint_clang_tidy_aspect")
load("@aspect_rules_lint//lint:lint_test.bzl", "lint_test")
load("@aspect_rules_lint//lint:ruff.bzl", "lint_ruff_aspect")
load(":pyright.bzl", _pyright_test = "pyright_test")

_clang_tidy = lint_clang_tidy_aspect(
    binary = Label("//tools/clang:clang_tidy"),
    configs = [Label("//cxx:.clang-format")],
    global_config = [Label("//cxx:.clang-tidy")],
    header_filter = "(^|.*/)cxx/.*",
    rule_kinds = [
        "cc_binary",
        "cc_library",
        "cc_test",
    ],
)

_ruff = lint_ruff_aspect(
    binary = Label("@aspect_rules_lint//lint:ruff_bin"),
    configs = [Label("//:pyproject.toml")],
)

clang_tidy_test = lint_test(aspect = _clang_tidy)
ruff_test = lint_test(aspect = _ruff)
pyright_test = _pyright_test

def clang_format_test(name = "clang_format"):
    """Check C and C++ files owned by the calling Bazel package."""
    _format_test(
        name = name,
        srcs = native.glob(
            [
                "**/*.c",
                "**/*.cc",
                "**/*.cpp",
                "**/*.cxx",
                "**/*.h",
                "**/*.hh",
                "**/*.hpp",
            ],
            allow_empty = True,
        ) + [Label("//cxx:.clang-format")],
        cc = Label("//tools/clang:clang_format"),
        fix_target = Label("//:format_cxx"),
    )
