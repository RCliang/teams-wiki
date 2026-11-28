"""Find the files the team chose to compile.

Source paths are relative to the workspace root. Include and exclude
globs are relative to each source directory.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from teams_wiki.config import ConfigError, SourceDirectory

SKIP_DIRECTORIES = frozenset({".git", ".hg", ".svn"})


@dataclass(frozen=True, slots=True)
class SourceFile:
    source: str
    path: str
    absolute: Path


def document_id(relative_path: str) -> str:
    """Page id for a workspace-relative path. Drops a trailing ``.md`` or ``.mdx``."""

    lowered = relative_path.lower()
    for suffix in (".mdx", ".md"):
        if lowered.endswith(suffix):
            return relative_path[: -len(suffix)]
    return relative_path


def discover_sources(
    sources: tuple[SourceDirectory, ...],
    root: Path,
) -> tuple[list[SourceFile], list[str]]:
    """Return matching files in path order, or raise ``ConfigError``."""

    workspace = root.resolve()
    problems: list[str] = []
    located: list[tuple[SourceDirectory, Path]] = []
    for source in sources:
        directory = (workspace / source.path).resolve()
        if not directory.is_relative_to(workspace):
            problems.append(f"source path {source.path!r} is outside the workspace root")
            continue
        if not directory.is_dir():
            problems.append(f"source path {source.path!r} is not a directory")
            continue
        located.append((source, directory))
    if problems:
        raise ConfigError(problems)

    found: list[SourceFile] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for source, directory in located:
        for absolute in _walk_files(directory):
            relative_to_source = absolute.relative_to(directory).as_posix()
            if not _selected(relative_to_source, source.include, source.exclude):
                continue
            workspace_relative = absolute.relative_to(workspace).as_posix()
            resolved = absolute.resolve()
            if not resolved.is_relative_to(workspace):
                warnings.append(
                    f"skipped {workspace_relative}: resolves outside the workspace root"
                )
                continue
            if workspace_relative in seen:
                warnings.append(
                    f"skipped duplicate {workspace_relative} from source {source.path}"
                )
                continue
            seen.add(workspace_relative)
            found.append(
                SourceFile(source=source.path, path=workspace_relative, absolute=absolute)
            )
    found.sort(key=lambda item: item.path)
    return found, warnings


def _walk_files(directory: Path):
    for dirpath, dirnames, filenames in os.walk(directory, followlinks=False):
        current = Path(dirpath)
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in SKIP_DIRECTORIES and not (current / name).is_symlink()
        )
        for name in sorted(filenames):
            path = current / name
            if path.is_file():
                yield path


def _selected(relative: str, include: tuple[str, ...], exclude: tuple[str, ...]) -> bool:
    if not any(_glob_match(relative, pattern) for pattern in include):
        return False
    return not any(_glob_match(relative, pattern) for pattern in exclude)


def _glob_match(relative: str, pattern: str) -> bool:
    return _compile_glob(pattern).fullmatch(relative) is not None


@lru_cache(maxsize=256)
def _compile_glob(pattern: str) -> re.Pattern[str]:
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            parts.append("(?:.*/)?")
            index += 3
            continue
        if pattern.startswith("**", index):
            parts.append(".*")
            index += 2
            continue
        char = pattern[index]
        if char == "*":
            parts.append("[^/]*")
        elif char == "?":
            parts.append("[^/]")
        else:
            parts.append(re.escape(char))
        index += 1
    return re.compile("^" + "".join(parts) + "$")
