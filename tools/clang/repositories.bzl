"""Repository rule for Clang analysis tools supplied by the host image."""

_TOOL_NAMES = [
    "clang++",
    "clang-format",
    "clang-tidy",
    "clangd",
]

def _executable_names(tool_name, suffix, windows):
    name = tool_name + suffix
    return [name + ".exe", name] if windows else [name]

def _suite_in_directory(directory, suffix, windows):
    suite = {}
    for tool_name in _TOOL_NAMES:
        for executable_name in _executable_names(tool_name, suffix, windows):
            candidate = directory.get_child(executable_name)
            if candidate.exists:
                suite[tool_name] = candidate
                break
        if tool_name not in suite:
            return None
    return suite

def _find_tool_suite(repository_ctx):
    windows = repository_ctx.os.name.lower().startswith("windows")
    suffixes = [""] + ["-" + str(version) for version in range(30, 13, -1)]
    root = repository_ctx.os.environ.get("CLANG_TOOLS_ROOT", "")

    if root:
        root_path = repository_ctx.path(root)
        for directory in [root_path.get_child("bin"), root_path]:
            for suffix in suffixes:
                suite = _suite_in_directory(directory, suffix, windows)
                if suite:
                    return suite
        fail(
            "CLANG_TOOLS_ROOT={} does not contain a matching clang++, " +
            "clang-format, clang-tidy, and clangd suite under its root or bin directory".format(
                root,
            ),
        )

    for suffix in suffixes:
        for executable_name in _executable_names("clang-format", suffix, windows):
            clang_format = repository_ctx.which(executable_name)
            if not clang_format:
                continue
            suite = _suite_in_directory(clang_format.dirname, suffix, windows)
            if suite:
                return suite

    fail(
        "Could not locate a matching clang++, clang-format, clang-tidy, and clangd suite. " +
        "Put one LLVM bin directory on PATH, or set CLANG_TOOLS_ROOT to its prefix.",
    )

def _local_clang_tools_impl(repository_ctx):
    suite = _find_tool_suite(repository_ctx)
    versions = []
    for tool_name in _TOOL_NAMES:
        tool = suite[tool_name]
        version = repository_ctx.execute([tool, "--version"])
        if version.return_code:
            fail(
                "{} --version failed:\n{}".format(
                    tool,
                    version.stderr,
                ),
            )
        repository_ctx.symlink(tool, tool_name)
        versions.append("{}: {}".format(tool_name, version.stdout.strip()))

    repository_ctx.file(
        "BUILD.bazel",
        """
package(default_visibility = ["//visibility:public"])

exports_files([
    "clang++",
    "clang-format",
    "clang-tidy",
    "clangd",
    "versions.txt",
])
""",
    )
    repository_ctx.file("versions.txt", "\n".join(versions) + "\n")

local_clang_tools = repository_rule(
    implementation = _local_clang_tools_impl,
    configure = True,
    environ = [
        "CLANG_TOOLS_ROOT",
        "PATH",
    ],
    local = True,
)
