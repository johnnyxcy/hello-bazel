from __future__ import annotations

from pathlib import Path

from compile_commands import (
    AqueryJson,
    CompileAction,
    build_entries,
    find_source,
    parse_actions,
    project_executable,
)


def test_find_source_handles_clang_and_msvc() -> None:
    assert find_source(("clang++", "-c", "src/example.cc", "-o", "example.o")) == (
        "src/example.cc"
    )
    assert find_source(("cl.exe", "/c", "src/example.cpp")) == "src/example.cpp"
    assert find_source(("cl.exe", "/Tpsrc/example.cpp")) == "src/example.cpp"


def test_parse_actions_expands_nested_input_sets() -> None:
    payload: AqueryJson = {
        "pathFragments": [
            {"id": 1, "label": "cxx"},
            {"id": 2, "label": "example.cc", "parentId": 1},
            {"id": 3, "label": "example.hpp", "parentId": 1},
        ],
        "artifacts": [
            {"id": 1, "pathFragmentId": 2},
            {"id": 2, "pathFragmentId": 3},
        ],
        "depSetOfFiles": [
            {"id": 1, "directArtifactIds": [1]},
            {"id": 2, "directArtifactIds": [2], "transitiveDepSetIds": [1]},
        ],
        "actions": [
            {
                "actionKey": "compile-example",
                "arguments": ["clang++", "-c", "cxx/example.cc"],
                "inputDepSetIds": [2],
            }
        ],
    }

    assert parse_actions(payload) == [
        CompileAction(
            action_key="compile-example",
            arguments=("clang++", "-c", "cxx/example.cc"),
            input_paths=frozenset(
                {
                    "cxx/example.cc",
                    "cxx/example.hpp",
                }
            ),
            source="cxx/example.cc",
        )
    ]


def test_build_entries_keeps_only_first_party_files(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    output_base = tmp_path / "output-base"
    source = workspace / "cxx/example.cc"
    header = workspace / "cxx/example.hpp"
    source.parent.mkdir(parents=True)
    _ = source.write_text("int main() { return 0; }\n")
    _ = header.write_text("#pragma once\n")

    action = CompileAction(
        action_key="compile-example",
        arguments=(
            "external/local_config_cc/cc_wrapper.sh",
            "-iquote",
            "external/eigen+",
            "-Iexternal/eigen+",
            "-Ibazel-out/bin/external/eigen+",
            "-c",
            "cxx/example.cc",
        ),
        input_paths=frozenset(
            {
                "external/eigen/Eigen/Core",
                "cxx/example.cc",
                "cxx/example.hpp",
            }
        ),
        source="cxx/example.cc",
    )

    entries = build_entries(
        [action],
        driver=Path("/llvm/bin/clang++"),
        execution_root=tmp_path / "execroot",
        output_base=output_base,
        workspace=workspace,
    )

    assert [Path(str(entry["file"])).name for entry in entries] == [
        "example.cc",
        "example.hpp",
    ]
    assert {entry["directory"] for entry in entries} == {str(workspace)}
    assert entries[0]["arguments"] == [
        "/llvm/bin/clang++",
        "-iquote",
        str(output_base / "external/eigen+"),
        f"-I{output_base / 'external/eigen+'}",
        "-Ibazel-out/bin/external/eigen+",
        "-c",
        "cxx/example.cc",
    ]


def test_project_executable_creates_stable_ide_path(tmp_path: Path) -> None:
    source = tmp_path / "bazel-output/clangd"
    destination = tmp_path / "workspace/.bazel-ide/clangd"
    source.parent.mkdir(parents=True)
    _ = source.write_bytes(b"clangd")
    source.chmod(0o755)

    project_executable(source, destination)

    assert destination.is_file()
    assert destination.read_bytes() == b"clangd"
    assert destination.resolve() == source.resolve()
