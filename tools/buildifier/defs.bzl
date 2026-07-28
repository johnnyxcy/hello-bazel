"""Package-local Buildifier test.

Keeping one test per Bazel package makes formatting checks participate in the
same action/test caching model as the language-specific checks.
"""

load("@buildifier_prebuilt//:rules.bzl", _buildifier_test = "buildifier_test")

def buildifier_test(name = "buildifier_check"):
    """Check the Starlark files owned by the calling Bazel package."""
    _buildifier_test(
        name = name,
        srcs = native.glob(
            [
                "*.bazel",
                "*.bzl",
                "*.sky",
                "BUILD",
            ],
            allow_empty = True,
        ),
        lint_mode = "warn",
    )
