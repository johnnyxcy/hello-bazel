"""Build pybind11 extension modules and generate their PEP 561 stubs."""

load("@pybind11_bazel//:build_defs.bzl", _pybind_extension = "pybind_extension")

def _pybind_stub_impl(ctx):
    extension_info = ctx.attr.extension[DefaultInfo]
    extension_files = extension_info.files.to_list()
    if len(extension_files) != 1:
        fail(
            "{} must produce exactly one extension file, got {}".format(
                ctx.attr.extension.label,
                len(extension_files),
            ),
        )

    extension = extension_files[0]
    output = ctx.actions.declare_file(ctx.label.name)
    args = ctx.actions.args()
    args.add("--extension", extension.path)
    args.add("--module-name", ctx.attr.module_name)
    args.add("--output", output.path)
    args.add("--")
    args.add_all(ctx.attr.stubgen_args)

    ctx.actions.run(
        arguments = [args],
        executable = ctx.executable.stubgen,
        inputs = depset(
            direct = extension_files,
            transitive = [
                extension_info.data_runfiles.files,
                extension_info.default_runfiles.files,
            ],
        ),
        mnemonic = "Pybind11Stubgen",
        outputs = [output],
        progress_message = "Generating %{output} from %{label}",
        tools = [ctx.attr.stubgen[DefaultInfo].files_to_run],
    )

    return [
        DefaultInfo(
            files = depset([output]),
            runfiles = ctx.runfiles(files = [output]),
        ),
    ]

_pybind_stub = rule(
    implementation = _pybind_stub_impl,
    attrs = {
        "extension": attr.label(
            mandatory = True,
        ),
        "module_name": attr.string(
            mandatory = True,
        ),
        "stubgen_args": attr.string_list(),
        "stubgen": attr.label(
            cfg = "exec",
            default = "//tools/pybind:stubgen",
            executable = True,
        ),
    },
)

def pybind_extension_with_stub(
        name,
        stubgen = "//tools/pybind:stubgen",
        stubgen_args = [],
        visibility = None,
        **kwargs):
    """Declare a pybind11 extension, generated `.pyi`, and artifact group.

    The extension target keeps `name`, so its output has the exact basename
    expected by `PYBIND11_MODULE`. The generated stub target is `<name>.pyi`;
    `<name>_artifacts` groups both files for wheel assembly.

    Args:
        name: Final Python package path and module basename.
        stubgen: Bazel adapter executable for a pybind11-stubgen implementation.
        stubgen_args: Additional arguments forwarded to pybind11-stubgen.
        visibility: Visibility shared by all generated targets.
        **kwargs: Arguments forwarded to pybind11_bazel's pybind_extension.
    """
    common_kwargs = {}
    if visibility != None:
        common_kwargs["visibility"] = visibility

    extension_kwargs = dict(kwargs)
    extension_kwargs.update(common_kwargs)
    _pybind_extension(
        name = name,
        **extension_kwargs
    )

    module_name = name.rpartition("/")[2]
    _pybind_stub(
        name = name + ".pyi",
        extension = ":" + name,
        module_name = module_name,
        stubgen = stubgen,
        stubgen_args = ["--exit-code"] + stubgen_args,
        **common_kwargs
    )

    native.filegroup(
        name = name + "_artifacts",
        srcs = [
            ":" + name,
            ":" + name + ".pyi",
        ],
        **common_kwargs
    )
