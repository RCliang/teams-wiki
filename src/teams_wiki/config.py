"""Load and validate team wiki config.

The compile stages are fixed. This module only accepts the three
decisions the team owns: source directories, extraction selection, and
graph rules.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from teams_wiki.errors import WikiError

EXTRACTION_KINDS = (
    "title",
    "frontmatter",
    "headings",
    "wikilinks",
    "markdown_links",
    "tags",
    "code",
)
LINK_KINDS = ("wikilinks", "markdown_links")
DEFAULT_EXTRACTION = (
    "title",
    "frontmatter",
    "headings",
    "wikilinks",
    "markdown_links",
    "tags",
)
DEFAULT_INCLUDE = ("**/*.md", "**/*.mdx")
UNRESOLVED_LINKS = ("stub", "ignore")
TOP_LEVEL_KEYS = ("sources", "extraction", "graph")
SOURCE_KEYS = ("path", "include", "exclude")
EXTRACTION_KEYS = ("select",)
GRAPH_KEYS = (
    "link_edges",
    "link_kinds",
    "unresolved_links",
    "tag_nodes",
    "heading_nodes",
    "directory_nodes",
)


class ConfigError(WikiError):
    """The config is missing, unreadable, or fails validation."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


@dataclass(frozen=True, slots=True)
class SourceDirectory:
    path: str
    include: tuple[str, ...] = DEFAULT_INCLUDE
    exclude: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExtractionConfig:
    select: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GraphConfig:
    link_edges: bool = True
    link_kinds: tuple[str, ...] = ()
    unresolved_links: str = "stub"
    tag_nodes: bool = False
    heading_nodes: bool = False
    directory_nodes: bool = False


@dataclass(frozen=True, slots=True)
class WikiConfig:
    sources: tuple[SourceDirectory, ...]
    extraction: ExtractionConfig
    graph: GraphConfig


def load_config(path: Path | str) -> WikiConfig:
    file = Path(path)
    if not file.is_file():
        raise ConfigError([f"config file {file} does not exist"])
    try:
        text = file.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError([f"config file {file} is not valid UTF-8"]) from exc
    suffix = file.suffix.lower()
    if suffix == ".toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError([f"could not parse {file}: {exc}"]) from exc
    elif suffix == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ConfigError([f"could not parse {file}: {exc}"]) from exc
    else:
        raise ConfigError([f"config file {file} must be .toml or .json"])
    return parse_config(data)


def parse_config(data: object) -> WikiConfig:
    if not isinstance(data, dict):
        raise ConfigError(["config must be a table"])
    errors: list[str] = []
    for key in sorted(set(data) - set(TOP_LEVEL_KEYS)):
        errors.append(f"unknown config key {key!r}")

    sources = _parse_sources(data.get("sources", None), errors)
    extraction, extraction_ok = _parse_extraction(data.get("extraction", {}), errors)
    graph = _parse_graph(
        data.get("graph", {}),
        extraction.select if extraction_ok else (),
        errors,
        check_dependencies=extraction_ok,
    )
    if errors:
        raise ConfigError(errors)
    return WikiConfig(sources=tuple(sources), extraction=extraction, graph=graph)


def _parse_sources(value: object, errors: list[str]) -> list[SourceDirectory]:
    if value is None:
        errors.append("sources must list at least one directory")
        return []
    if not isinstance(value, list):
        errors.append("sources must be a list of directories")
        return []
    if not value:
        errors.append("sources must list at least one directory")
        return []
    sources: list[SourceDirectory] = []
    for index, item in enumerate(value):
        label = f"sources[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{label} must be a table")
            continue
        for key in sorted(set(item) - set(SOURCE_KEYS)):
            errors.append(f"{label} has unknown key {key!r}")
        path = item.get("path")
        if not isinstance(path, str) or not path.strip():
            errors.append(f"{label}.path must be a relative directory")
            continue
        normalized = _normalize_source_path(path)
        if normalized is None:
            errors.append(f"{label}.path must be a relative directory")
            continue
        include = _parse_globs(
            item.get("include", list(DEFAULT_INCLUDE)),
            f"{label}.include",
            errors,
            default=DEFAULT_INCLUDE,
            allow_empty=False,
        )
        exclude = _parse_globs(
            item.get("exclude", []),
            f"{label}.exclude",
            errors,
            default=(),
            allow_empty=True,
        )
        if include is None or exclude is None:
            continue
        sources.append(SourceDirectory(path=normalized, include=include, exclude=exclude))
    return sources


def _normalize_source_path(path: str) -> str | None:
    posix = path.strip().replace("\\", "/")
    if posix.startswith("/"):
        return None
    parts = [part for part in posix.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        return None
    if not parts:
        return "."
    return "/".join(parts)


def _parse_globs(
    value: object,
    label: str,
    errors: list[str],
    *,
    default: tuple[str, ...],
    allow_empty: bool,
) -> tuple[str, ...] | None:
    if value is None:
        return default
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        errors.append(f"{label} must be a list of glob strings")
        return None
    globs = tuple(item.strip() for item in value)
    if not allow_empty and not globs:
        errors.append(f"{label} must list at least one glob")
        return None
    for item in globs:
        if not item or item.startswith("/") or ".." in item.split("/"):
            errors.append(f"{label} entry {item!r} must be a relative glob")
            return None
    return globs


def _parse_extraction(value: object, errors: list[str]) -> tuple[ExtractionConfig, bool]:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        errors.append("extraction must be a table")
        return ExtractionConfig(select=()), False
    for key in sorted(set(value) - set(EXTRACTION_KEYS)):
        errors.append(f"extraction has unknown key {key!r}")
    if "select" not in value:
        return ExtractionConfig(select=DEFAULT_EXTRACTION), True
    selected = _parse_kind_list(value.get("select"), "extraction.select", errors, EXTRACTION_KINDS)
    if selected is None:
        return ExtractionConfig(select=()), False
    return ExtractionConfig(select=selected), True


def _parse_graph(
    value: object,
    selected: tuple[str, ...],
    errors: list[str],
    *,
    check_dependencies: bool,
) -> GraphConfig:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        errors.append("graph must be a table")
        return GraphConfig()
    for key in sorted(set(value) - set(GRAPH_KEYS)):
        errors.append(f"graph has unknown key {key!r}")

    link_edges = _parse_bool(value.get("link_edges", True), "graph.link_edges", errors)
    unresolved = value.get("unresolved_links", "stub")
    if not isinstance(unresolved, str) or unresolved not in UNRESOLVED_LINKS:
        errors.append("graph.unresolved_links must be 'stub' or 'ignore'")
        unresolved = "stub"
    tag_nodes = _parse_bool(value.get("tag_nodes", False), "graph.tag_nodes", errors)
    heading_nodes = _parse_bool(value.get("heading_nodes", False), "graph.heading_nodes", errors)
    directory_nodes = _parse_bool(
        value.get("directory_nodes", False), "graph.directory_nodes", errors
    )

    if "link_kinds" in value:
        link_kinds = _parse_kind_list(value.get("link_kinds"), "graph.link_kinds", errors, LINK_KINDS)
    else:
        link_kinds = tuple(kind for kind in LINK_KINDS if kind in selected)
    if link_kinds is None:
        link_kinds = ()

    if check_dependencies:
        selected_set = set(selected)
        if "link_kinds" in value:
            for kind in link_kinds:
                if kind not in selected_set:
                    errors.append(
                        f"graph.link_kinds includes {kind!r}, which extraction.select does not enable"
                    )
        if tag_nodes and "tags" not in selected_set:
            errors.append("graph.tag_nodes requires extraction.select to include 'tags'")
        if heading_nodes and "headings" not in selected_set:
            errors.append("graph.heading_nodes requires extraction.select to include 'headings'")

    return GraphConfig(
        link_edges=link_edges,
        link_kinds=link_kinds,
        unresolved_links=unresolved,
        tag_nodes=tag_nodes,
        heading_nodes=heading_nodes,
        directory_nodes=directory_nodes,
    )


def _parse_bool(value: object, label: str, errors: list[str]) -> bool:
    if isinstance(value, bool):
        return value
    errors.append(f"{label} must be a boolean")
    return False


def _parse_kind_list(
    value: object,
    label: str,
    errors: list[str],
    allowed: tuple[str, ...],
) -> tuple[str, ...] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        errors.append(f"{label} must be a list of strings")
        return None
    unknown = sorted({item for item in value if item not in allowed})
    if unknown:
        allowed_text = ", ".join(allowed)
        errors.append(f"{label} has unknown kinds {unknown}; expected one of {allowed_text}")
        return None
    seen: list[str] = []
    for item in value:
        if item not in seen:
            seen.append(item)
    return tuple(seen)
