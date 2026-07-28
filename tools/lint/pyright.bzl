"""A cacheable Pyright check and test for aspect_rules_py targets.

Pyright is not built into rules_lint. This repository-owned rule reads
rules_py's public PyInfo provider and creates one validation action at the
caller's chosen package boundary.
"""

load("@aspect_rules_py//py:defs.bzl", "PyInfo")
load("@bazel_skylib//rules:build_test.bzl", "build_test")

_MNEMONIC = "PyrightCheck"
_PYTHON_EXTENSIONS = ["py", "pyi"]

def _relative_path(path, start):
    """Return path relative to start; both inputs are execroot-relative."""
    path_parts = [part for part in path.split("/") if part]
    start_parts = [part for part in start.split("/") if part]
    common_count = 0
    for index in range(min(len(path_parts), len(start_parts))):
        if path_parts[index] != start_parts[index]:
            break
        common_count = index + 1

    parts = [".."] * (len(start_parts) - common_count)
    parts.extend(path_parts[common_count:])
    return "/".join(parts) if parts else "."

def _resolve_import_path(import_path, workspace_name, bin_dir_path):
    """Map a rules_py runfiles import root to execroot source/bin paths."""
    if import_path == workspace_name or import_path == ".":
        return [".", bin_dir_path]

    if import_path.startswith(workspace_name + "/"):
        relative = import_path[len(workspace_name) + 1:]
        return [
            relative,
            bin_dir_path + "/" + relative,
        ]

    external = "external/" + import_path
    return [
        external,
        bin_dir_path + "/" + external,
    ]

def _pyright_check_impl(ctx):
    direct_sources = {}
    transitive_sources = []
    import_paths = {}

    for target in ctx.attr.srcs:
        for source in target[DefaultInfo].files.to_list():
            if source.extension in _PYTHON_EXTENSIONS:
                direct_sources[source.path] = source

        info = target[PyInfo]
        transitive_sources.append(info.transitive_sources)
        for import_path in info.imports.to_list():
            if import_path == ctx.workspace_name or import_path == ".":
                continue
            for resolved in _resolve_import_path(
                import_path,
                ctx.workspace_name,
                ctx.bin_dir.path,
            ):
                import_paths[resolved] = True

    if not direct_sources:
        fail("{} has no direct Python sources".format(ctx.label))

    all_sources = depset(transitive = transitive_sources)
    first_party_sources = {}
    for source in all_sources.to_list():
        if (
            source.extension in _PYTHON_EXTENSIONS and
            not source.short_path.startswith("../")
        ):
            first_party_sources[source.short_path] = source

    overlay = ctx.actions.declare_directory(ctx.label.name + ".pyright_srcs")
    overlay_args = ctx.actions.args()
    overlay_args.add("--output", overlay.path)
    for short_path in sorted(first_party_sources.keys()):
        overlay_args.add("--file")
        overlay_args.add(first_party_sources[short_path].path)
        overlay_args.add(short_path)

    ctx.actions.run(
        arguments = [overlay_args],
        executable = ctx.executable._overlay,
        inputs = depset(first_party_sources.values()),
        mnemonic = "PyrightSourceOverlay",
        outputs = [overlay],
        progress_message = "Assembling Python sources for %{label}",
        tools = [ctx.attr._overlay[DefaultInfo].files_to_run],
    )

    generated_config = ctx.actions.declare_file(
        "{}.pyrightconfig.json".format(ctx.label.name),
    )
    config_dir = generated_config.dirname
    ctx.actions.write(
        content = json.encode({
            "extends": _relative_path(ctx.file._config.path, config_dir),
            "extraPaths": [_relative_path(overlay.path, config_dir)] + [
                _relative_path(path, config_dir)
                for path in sorted(import_paths.keys())
            ],
            "stubPath": _relative_path(overlay.path, config_dir),
            # Explicit CLI files below define the affected package boundary.
            "include": [],
        }),
        output = generated_config,
    )

    sources = [
        direct_sources[path]
        for path in sorted(direct_sources.keys())
    ]
    report = ctx.actions.declare_file(ctx.label.name + ".txt")
    args = ctx.actions.args()
    args.add("--project", generated_config.path)
    args.add_all([
        overlay.path + "/" + source.short_path
        for source in sources
    ])

    ctx.actions.run_shell(
        arguments = [args],
        command = """
set +e
{pyright} "$@" > {report} 2>&1
readonly STATUS=$?
set -e

if [[ "$STATUS" -ne 0 ]]; then
  cat {report} >&2
  exit "$STATUS"
fi
""".format(
            pyright = ctx.executable._pyright.path,
            report = report.path,
        ),
        env = {"BAZEL_BINDIR": "."},
        inputs = depset(
            direct = [ctx.file._config, generated_config, overlay],
            transitive = transitive_sources,
        ),
        mnemonic = _MNEMONIC,
        outputs = [report],
        progress_message = "Type-checking %{label} with Pyright",
        tools = [ctx.executable._pyright],
    )

    return [DefaultInfo(files = depset([report]))]

_pyright_check = rule(
    implementation = _pyright_check_impl,
    attrs = {
        "srcs": attr.label_list(
            mandatory = True,
            providers = [PyInfo],
        ),
        "_config": attr.label(
            allow_single_file = True,
            default = "//:pyrightconfig.base.json",
        ),
        "_overlay": attr.label(
            cfg = "exec",
            default = "//tools/lint:pyright_overlay",
            executable = True,
        ),
        "_pyright": attr.label(
            cfg = "exec",
            default = "//tools/lint:pyright_bin",
            executable = True,
        ),
    },
)

def pyright_test(name, srcs, tags = [], visibility = None):
    """Create a cached Pyright action exposed as a normal Bazel test.

    Args:
        name: Public test target name.
        srcs: Python targets defining the type-check boundary.
        tags: Tags applied to the generated test.
        visibility: Optional visibility of the generated test.
    """
    check_name = name + "_check"
    _pyright_check(
        name = check_name,
        srcs = srcs,
        tags = tags + ["manual"],
        testonly = True,
        visibility = ["//visibility:private"],
    )

    test_kwargs = {"tags": tags}
    if visibility != None:
        test_kwargs["visibility"] = visibility

    build_test(
        name = name,
        targets = [":" + check_name],
        **test_kwargs
    )
