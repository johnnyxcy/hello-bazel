"""Generate a clang compilation database directly from Bazel aquery output."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath
from typing import NotRequired, TypedDict, cast

SOURCE_SUFFIXES = frozenset(
    {
        ".c",
        ".cc",
        ".cpp",
        ".cxx",
        ".m",
        ".mm",
    }
)
HEADER_SUFFIXES = frozenset(
    {
        ".h",
        ".hh",
        ".hpp",
        ".hxx",
        ".inc",
        ".ipp",
        ".tpp",
    }
)
_JOINED_PATH_FLAGS = (
    "-F",
    "-I",
    "-iframework",
    "-iquote",
    "-isystem",
    "/I",
)


class PathFragmentJson(TypedDict):
    """Path-fragment fields emitted by Bazel's JSON aquery format."""

    id: int
    label: str
    parentId: NotRequired[int]


class ArtifactJson(TypedDict):
    """Artifact fields emitted by Bazel's JSON aquery format."""

    id: int
    pathFragmentId: int


class DepSetJson(TypedDict):
    """Nested input-set fields emitted by Bazel's JSON aquery format."""

    id: int
    directArtifactIds: NotRequired[list[int]]
    transitiveDepSetIds: NotRequired[list[int]]


class ActionJson(TypedDict):
    """Compile-action fields used from Bazel's JSON aquery format."""

    actionKey: NotRequired[str]
    arguments: list[str]
    inputDepSetIds: NotRequired[list[int]]


class AqueryJson(TypedDict):
    """Subset of Bazel's JSON aquery schema consumed by this tool."""

    actions: NotRequired[list[ActionJson]]
    artifacts: NotRequired[list[ArtifactJson]]
    depSetOfFiles: NotRequired[list[DepSetJson]]
    pathFragments: NotRequired[list[PathFragmentJson]]


class CompileCommandEntry(TypedDict):
    """One clang compilation database entry."""

    arguments: list[str]
    directory: str
    file: str


@dataclass(frozen=True)
class CompileAction:
    """One first-party C-family compilation action."""

    action_key: str
    arguments: tuple[str, ...]
    input_paths: frozenset[str]
    source: str


def find_source(arguments: tuple[str, ...]) -> str | None:
    """Find the primary source file in a GCC/Clang/MSVC command line."""
    for index, argument in enumerate(arguments[:-1]):
        if argument.lower() in {"-c", "/c"}:
            candidate = arguments[index + 1]
            if PurePosixPath(candidate).suffix in SOURCE_SUFFIXES:
                return candidate

    for argument in arguments:
        lowered = argument.lower()
        if lowered.startswith(("/tc", "/tp")):
            candidate = argument[3:]
            if PurePosixPath(candidate).suffix in SOURCE_SUFFIXES:
                return candidate

    return next(
        (
            argument
            for argument in arguments
            if not argument.startswith("-")
            and PurePosixPath(argument).suffix in SOURCE_SUFFIXES
        ),
        None,
    )


def parse_actions(payload: AqueryJson) -> list[CompileAction]:
    """Convert a Bazel aquery payload into compile actions with expanded inputs."""
    fragments = {fragment["id"]: fragment for fragment in payload.get("pathFragments", [])}
    artifacts = {
        artifact["id"]: artifact["pathFragmentId"]
        for artifact in payload.get("artifacts", [])
    }
    dep_sets = {dep_set["id"]: dep_set for dep_set in payload.get("depSetOfFiles", [])}

    @cache
    def fragment_path(fragment_id: int) -> str:
        fragment = fragments[fragment_id]
        parent_id = fragment.get("parentId")
        if parent_id is None:
            return fragment["label"]
        return "{}/{}".format(fragment_path(parent_id), fragment["label"])

    @cache
    def dep_set_artifact_ids(dep_set_id: int) -> frozenset[int]:
        dep_set = dep_sets[dep_set_id]
        artifact_ids = set(dep_set.get("directArtifactIds", []))
        for transitive_id in dep_set.get("transitiveDepSetIds", []):
            artifact_ids.update(dep_set_artifact_ids(transitive_id))
        return frozenset(artifact_ids)

    actions: list[CompileAction] = []
    for index, raw_action in enumerate(payload.get("actions", [])):
        arguments = tuple(raw_action["arguments"])
        source = find_source(arguments)
        if source is None:
            continue

        input_ids: set[int] = set()
        for dep_set_id in raw_action.get("inputDepSetIds", []):
            input_ids.update(dep_set_artifact_ids(dep_set_id))
        input_paths = frozenset(
            fragment_path(artifacts[artifact_id])
            for artifact_id in input_ids
            if artifact_id in artifacts
        )
        actions.append(
            CompileAction(
                action_key=raw_action.get("actionKey", f"action-{index}"),
                arguments=arguments,
                input_paths=input_paths,
                source=source,
            )
        )
    return actions


def _first_party_path(path: str, workspace: Path) -> str | None:
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            candidate = candidate.relative_to(workspace)
        except ValueError:
            return None

    normalized = PurePosixPath(candidate.as_posix())
    if (
        normalized.is_absolute()
        or ".." in normalized.parts
        or normalized.parts[:1] in {("bazel-out",), ("external",)}
    ):
        return None

    workspace_candidate = workspace.joinpath(*normalized.parts)
    if not workspace_candidate.is_file():
        return None
    return normalized.as_posix()


def _common_parent_score(first: str, second: str) -> int:
    first_parts = PurePosixPath(first).parent.parts
    second_parts = PurePosixPath(second).parent.parts
    score = 0
    for first_part, second_part in zip(first_parts, second_parts, strict=False):
        if first_part != second_part:
            break
        score += 1
    return score


def _stable_path(
    value: str,
    *,
    execution_root: Path,
    output_base: Path,
    workspace: Path,
) -> str:
    """Map paths from Bazel's transient execroot into stable IDE locations."""
    candidate = Path(value)
    if candidate.is_absolute():
        try:
            relative = candidate.relative_to(execution_root)
        except ValueError:
            return value
        if relative.parts[:1] == ("external",):
            return str(output_base / relative)
        return str(workspace / relative)

    normalized = PurePosixPath(value)
    if normalized.parts[:1] == ("external",):
        return str(output_base.joinpath(*normalized.parts))
    return value


def _stable_arguments(
    arguments: tuple[str, ...],
    *,
    driver: Path,
    execution_root: Path,
    output_base: Path,
    workspace: Path,
) -> list[str]:
    """Rewrite path-bearing compiler arguments without changing compiler flags."""
    stable: list[str] = []
    for argument in arguments:
        rewritten = _stable_path(
            argument,
            execution_root=execution_root,
            output_base=output_base,
            workspace=workspace,
        )
        if rewritten != argument:
            stable.append(rewritten)
            continue

        for flag in _JOINED_PATH_FLAGS:
            if not argument.startswith(flag):
                continue
            value = argument.removeprefix(flag)
            rewritten_value = _stable_path(
                value,
                execution_root=execution_root,
                output_base=output_base,
                workspace=workspace,
            )
            if rewritten_value != value:
                rewritten = flag + rewritten_value
            break
        stable.append(rewritten)
    if stable:
        stable[0] = str(driver)
    return stable


def build_entries(
    actions: list[CompileAction],
    *,
    driver: Path,
    execution_root: Path,
    output_base: Path,
    workspace: Path,
) -> list[CompileCommandEntry]:
    """Build location-stable source and header compilation database entries."""
    source_actions: dict[str, CompileAction] = {}
    header_actions: dict[str, list[CompileAction]] = {}

    for action in actions:
        source = _first_party_path(action.source, workspace)
        if source is None:
            continue
        _ = source_actions.setdefault(source, action)

        for input_path in action.input_paths:
            header = _first_party_path(input_path, workspace)
            if header is None or PurePosixPath(header).suffix not in HEADER_SUFFIXES:
                continue
            header_path: str = header
            header_actions.setdefault(header_path, []).append(action)

    selected_actions = dict(source_actions)
    for header_path, candidates in header_actions.items():
        _ = selected_actions.setdefault(
            header_path,
            max(
                candidates,
                key=lambda action: _common_parent_score(header_path, action.source),
            ),
        )

    return [
        {
            "arguments": _stable_arguments(
                action.arguments,
                driver=driver,
                execution_root=execution_root,
                output_base=output_base,
                workspace=workspace,
            ),
            "directory": str(workspace),
            "file": str(workspace / path),
        }
        for path, action in sorted(selected_actions.items())
    ]


def _run(
    command: list[str],
    *,
    cwd: Path,
) -> str:
    process = subprocess.run(
        command,
        capture_output=True,
        check=False,
        cwd=cwd,
        text=True,
    )
    if process.returncode != 0:
        raise RuntimeError(
            "Command failed with status {}:\n{}\n{}".format(
                process.returncode,
                " ".join(command),
                process.stderr,
            )
        )
    return process.stdout


def _load_aquery(
    *,
    bazel: str,
    bazel_args: list[str],
    target: str,
    workspace: Path,
) -> AqueryJson:
    if not target.startswith(("//", "@")):
        raise ValueError(f"Expected a Bazel target pattern, got {target!r}")

    query = f'mnemonic("(Objc|Cpp|Cuda)Compile", deps({target}))'
    output = _run(
        [
            bazel,
            "aquery",
            query,
            "--output=jsonproto",
            "--include_artifacts=true",
            "--features=-compiler_param_file",
            "--lockfile_mode=error",
            "--noshow_progress",
            "--ui_event_filters=-info",
            *bazel_args,
        ],
        cwd=workspace,
    )
    # Bazel owns this JSON schema; TypedDicts above document the subset used.
    return cast(AqueryJson, json.loads(output))


def _write_database(output: Path, entries: list[CompileCommandEntry]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=output.parent,
        mode="w",
        prefix=output.name,
        suffix=".tmp",
        delete=False,
        encoding="utf-8",
    ) as temporary_file:
        json.dump(entries, temporary_file, indent=2)
        _ = temporary_file.write("\n")
        temporary_path = Path(temporary_file.name)
    _ = temporary_path.replace(output)


def project_executable(source: Path, destination: Path) -> None:
    """Expose a Bazel-built executable at a configuration-independent IDE path."""
    resolved_source = source.resolve(strict=True)
    if not resolved_source.is_file() or not os.access(resolved_source, os.X_OK):
        raise ValueError(f"not an executable file: {resolved_source}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        delete=False,
    ) as temporary_file:
        temporary = Path(temporary_file.name)
    temporary.unlink()

    try:
        try:
            temporary.symlink_to(resolved_source)
        except OSError:
            # Windows commonly disallows unprivileged symlinks. An atomic copy
            # keeps the projection portable while preserving executable mode.
            _ = shutil.copy2(resolved_source, temporary)
        _ = temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    """Run the compilation-database generator."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--bazel", default="bazel")
    _ = parser.add_argument("--bazel-arg", action="append", default=[])
    _ = parser.add_argument("--clangd", required=True)
    _ = parser.add_argument("--clangd-output", default=".bazel-ide/clangd")
    _ = parser.add_argument("--driver", required=True)
    _ = parser.add_argument("--output", default="compile_commands.json")
    _ = parser.add_argument("--target", action="append", required=True)
    options = parser.parse_args(argv)

    try:
        workspace = Path(os.environ["BUILD_WORKSPACE_DIRECTORY"]).resolve()
    except KeyError:
        parser.error("run this tool with `bazel run`, from a Bazel workspace")

    driver = Path(options.driver)
    if not driver.is_absolute():
        driver = workspace / driver
    if not driver.is_file():
        parser.error(f"Clang driver does not exist: {driver}")
    driver = driver.resolve()

    clangd = Path(options.clangd)
    if not clangd.is_absolute():
        clangd = workspace / clangd
    if not clangd.is_file():
        parser.error(f"clangd does not exist: {clangd}")
    clangd = clangd.resolve()

    execution_root = Path(
        _run(
            [options.bazel, "info", "execution_root", "--lockfile_mode=error"],
            cwd=workspace,
        ).strip()
    )
    output_base = Path(
        _run(
            [options.bazel, "info", "output_base", "--lockfile_mode=error"],
            cwd=workspace,
        ).strip()
    )

    actions_by_key: dict[str, CompileAction] = {}
    for target in options.target:
        payload = _load_aquery(
            bazel=options.bazel,
            bazel_args=options.bazel_arg,
            target=target,
            workspace=workspace,
        )
        for action in parse_actions(payload):
            actions_by_key[action.action_key] = action

    entries = build_entries(
        list(actions_by_key.values()),
        driver=driver,
        execution_root=execution_root,
        output_base=output_base,
        workspace=workspace,
    )
    if not entries:
        raise RuntimeError("Bazel returned no first-party C-family compile actions")

    output = Path(options.output)
    if not output.is_absolute():
        output = workspace / output
    _write_database(output, entries)

    clangd_output = Path(options.clangd_output)
    if not clangd_output.is_absolute():
        clangd_output = workspace / clangd_output
    try:
        _ = clangd_output.relative_to(workspace)
    except ValueError:
        parser.error(f"clangd output must stay inside the workspace: {clangd_output}")
    project_executable(clangd, clangd_output)

    source_count = sum(
        Path(entry["file"]).suffix in SOURCE_SUFFIXES
        for entry in entries
    )
    print(
        f"Wrote {len(entries)} entries "
        f"({source_count} sources, {len(entries) - source_count} headers) to {output}"
    )
    print(f"Projected clangd to {clangd_output}")
    return 0
