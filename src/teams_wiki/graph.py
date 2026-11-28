"""Build the wiki graph from extracted documents.

Page nodes always exist. Link, tag, heading, and directory nodes are
added only when the graph config asks for them, and link or tag or
heading nodes only from fields extraction already published.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from teams_wiki.config import GraphConfig

PAGE_SUFFIXES = (".mdx", ".md")


def build_graph(documents: list[dict], graph: GraphConfig) -> tuple[dict, list[str]]:
    """Return ``{"nodes", "edges"}`` and warnings. Does not read files."""

    ordered = sorted(documents, key=lambda document: document["id"])
    warnings: list[str] = []
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    seen_edges: set[tuple] = set()

    def add_node(node: dict) -> None:
        nodes.setdefault(node["id"], node)

    def add_edge(edge: dict) -> None:
        key = (
            edge["kind"],
            edge["source"],
            edge["target"],
            edge.get("via", ""),
            edge.get("anchor") or "",
        )
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append(edge)

    page_ids = {document["id"] for document in ordered}
    by_suffix: dict[str, list[str]] = {}
    for document in ordered:
        add_node(_page_node(document))
        for suffix in _suffixes(document["id"]):
            by_suffix.setdefault(suffix, []).append(document["id"])

    aliases = _index_aliases(ordered, page_ids, by_suffix, warnings)

    if graph.link_edges:
        for document in ordered:
            for kind in graph.link_kinds:
                for link in _as_list(document.get("extracted", {}).get(kind)):
                    _add_link(
                        document,
                        kind,
                        link,
                        graph.unresolved_links,
                        page_ids,
                        by_suffix,
                        aliases,
                        add_node,
                        add_edge,
                        warnings,
                    )

    if graph.tag_nodes:
        _add_tags(ordered, add_node, add_edge)
    if graph.heading_nodes:
        _add_headings(ordered, add_node, add_edge)
    if graph.directory_nodes:
        _add_directories(ordered, add_node, add_edge)

    return {
        "nodes": sorted(nodes.values(), key=lambda node: (node["kind"], node["id"])),
        "edges": sorted(
            edges,
            key=lambda edge: (
                edge["kind"],
                edge["source"],
                edge["target"],
                edge.get("via", ""),
                edge.get("anchor") or "",
            ),
        ),
    }, warnings


def _page_node(document: dict) -> dict:
    return {
        "id": f"page:{document['id']}",
        "kind": "page",
        "label": _page_label(document),
        "path": document["path"],
        "source": document["source"],
    }


def _page_label(document: dict) -> str:
    title = (document.get("extracted") or {}).get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()
    return document["id"].rsplit("/", 1)[-1]


def _suffixes(page_id: str) -> list[str]:
    parts = page_id.split("/")
    return ["/".join(parts[index:]) for index in range(len(parts))]


def _index_aliases(
    documents: list[dict],
    page_ids: set[str],
    by_suffix: dict[str, list[str]],
    warnings: list[str],
) -> dict[str, str]:
    claimed: dict[str, list[str]] = {}
    for document in documents:
        for alias in _aliases(document):
            owners = claimed.setdefault(alias, [])
            if document["id"] not in owners:
                owners.append(document["id"])

    indexed: dict[str, str] = {}
    for alias, owners in claimed.items():
        if len(owners) > 1:
            warnings.append(
                f"alias {alias!r} is claimed by {', '.join(owners)}; ignored"
            )
            continue
        owner = owners[0]
        if alias == owner:
            continue
        if alias in page_ids:
            warnings.append(
                f"alias {alias!r} on {owner} ignored because it matches page {alias!r}"
            )
            continue
        suffix_hits = by_suffix.get(alias, [])
        if len(suffix_hits) == 1 and suffix_hits[0] != owner:
            warnings.append(
                f"alias {alias!r} on {owner} ignored because it matches page {suffix_hits[0]!r}"
            )
            continue
        indexed[alias] = owner
    return indexed


def _aliases(document: dict) -> list[str]:
    frontmatter = (document.get("extracted") or {}).get("frontmatter")
    if not isinstance(frontmatter, dict) or "aliases" not in frontmatter:
        return []
    return _string_list(frontmatter.get("aliases"))


def _string_list(value: object) -> list[str]:
    if isinstance(value, list):
        items: list[object] = list(value)
    elif isinstance(value, str):
        items = [part.strip() for part in value.split(",")]
    elif value is None:
        return []
    else:
        items = [value]
    result: list[str] = []
    for item in items:
        if isinstance(item, str):
            text = item.strip()
        elif item is None or isinstance(item, bool):
            continue
        else:
            text = str(item).strip()
        if text:
            result.append(text)
    return result


def _add_link(
    document: dict,
    kind: str,
    link: object,
    unresolved_links: str,
    page_ids: set[str],
    by_suffix: dict[str, list[str]],
    aliases: dict[str, str],
    add_node,
    add_edge,
    warnings: list[str],
) -> None:
    if not isinstance(link, dict):
        return
    raw = link.get("target")
    if not isinstance(raw, str) or not raw.strip():
        return
    label = "wikilink" if kind == "wikilinks" else "markdown link"
    if kind == "markdown_links" and _ignored_markdown_target(raw):
        return
    if kind == "wikilinks":
        resolved, status = _resolve_wikilink(raw, page_ids, by_suffix, aliases)
    else:
        resolved = _relative_page_id(document["path"], raw)
        if resolved is None:
            warnings.append(
                f"{label} {raw!r} in {document['path']} escapes the workspace; ignored"
            )
            return
        status = "exact" if resolved in page_ids else "unresolved"

    if status == "ambiguous":
        matches = ", ".join(sorted(by_suffix.get(_normalize_wikilink(raw), [])))
        warnings.append(
            f"ambiguous wikilink {raw!r} in {document['path']} matches {matches}"
        )
        return
    if resolved is None:
        return
    if status == "unresolved":
        if unresolved_links == "stub":
            add_node(
                {
                    "id": f"page:{resolved}",
                    "kind": "page",
                    "label": resolved.rsplit("/", 1)[-1],
                    "stub": True,
                }
            )
            warnings.append(
                f"unresolved {label} {raw!r} in {document['path']}; "
                f"created stub page:{resolved}"
            )
        else:
            warnings.append(f"unresolved {label} {raw!r} in {document['path']}; ignored")
            return

    edge = {
        "source": f"page:{document['id']}",
        "target": f"page:{resolved}",
        "kind": "link",
        "via": kind,
    }
    anchor = link.get("anchor")
    if isinstance(anchor, str) and anchor:
        edge["anchor"] = anchor
    link_label = link.get("label")
    if isinstance(link_label, str) and link_label:
        edge["label"] = link_label
    add_edge(edge)


def _resolve_wikilink(
    target: str,
    page_ids: set[str],
    by_suffix: dict[str, list[str]],
    aliases: dict[str, str],
) -> tuple[str | None, str]:
    normalized = _normalize_wikilink(target)
    if not normalized:
        return None, "empty"
    if normalized in page_ids:
        return normalized, "exact"
    matches = by_suffix.get(normalized, [])
    if len(matches) == 1:
        return matches[0], "suffix"
    alias = aliases.get(target.strip()) or aliases.get(normalized)
    if alias:
        return alias, "alias"
    if len(matches) > 1:
        return None, "ambiguous"
    return normalized, "unresolved"


def _normalize_wikilink(target: str) -> str:
    value = target.strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    value = value.strip("/")
    return _strip_page_suffix(value)


def _relative_page_id(document_path: str, target: str) -> str | None:
    if target.startswith(("/", "\\")):
        return None
    parts = list(PurePosixPath(document_path).parent.parts)
    for part in target.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return None
            parts.pop()
            continue
        parts.append(part)
    if not parts:
        return None
    return _strip_page_suffix("/".join(parts))


def _strip_page_suffix(value: str) -> str:
    lowered = value.lower()
    for suffix in PAGE_SUFFIXES:
        if lowered.endswith(suffix):
            return value[: -len(suffix)]
    return value


def _ignored_markdown_target(target: str) -> bool:
    path = target.split("?", 1)[0].split("#", 1)[0]
    suffix = PurePosixPath(path).suffix.lower()
    if not suffix or suffix in PAGE_SUFFIXES:
        return False
    return True


def _add_tags(documents: list[dict], add_node, add_edge) -> None:
    for document in documents:
        for tag in _as_list(document.get("extracted", {}).get("tags")):
            if not isinstance(tag, str) or not tag:
                continue
            node_id = f"tag:{tag}"
            add_node({"id": node_id, "kind": "tag", "label": tag})
            add_edge(
                {"source": f"page:{document['id']}", "target": node_id, "kind": "tag"}
            )


def _add_headings(documents: list[dict], add_node, add_edge) -> None:
    for document in documents:
        stack: list[tuple[int, str]] = [(0, f"page:{document['id']}")]
        for heading in _as_list(document.get("extracted", {}).get("headings")):
            if not isinstance(heading, dict):
                continue
            level = heading.get("level")
            anchor = heading.get("anchor")
            text = heading.get("text")
            if not isinstance(level, int) or not isinstance(anchor, str) or not isinstance(text, str):
                continue
            node_id = f"heading:{document['id']}#{anchor}"
            add_node(
                {
                    "id": node_id,
                    "kind": "heading",
                    "label": text,
                    "path": document["path"],
                    "level": level,
                }
            )
            while stack and stack[-1][0] >= level:
                stack.pop()
            parent = stack[-1][1] if stack else f"page:{document['id']}"
            add_edge({"source": parent, "target": node_id, "kind": "heading"})
            stack.append((level, node_id))


def _add_directories(documents: list[dict], add_node, add_edge) -> None:
    needed: set[str] = set()
    parents: dict[str, str] = {}
    for document in documents:
        parent = PurePosixPath(document["path"]).parent.as_posix()
        parents[document["id"]] = parent
        while parent not in (".", ""):
            needed.add(parent)
            parent = PurePosixPath(parent).parent.as_posix()
    for directory in sorted(needed):
        add_node(
            {
                "id": f"dir:{directory}",
                "kind": "directory",
                "label": directory.rsplit("/", 1)[-1],
                "path": directory,
            }
        )
        parent = PurePosixPath(directory).parent.as_posix()
        if parent in needed:
            add_edge(
                {"source": f"dir:{parent}", "target": f"dir:{directory}", "kind": "contains"}
            )
    for document in documents:
        parent = parents[document["id"]]
        if parent in needed:
            add_edge(
                {
                    "source": f"dir:{parent}",
                    "target": f"page:{document['id']}",
                    "kind": "contains",
                }
            )


def _as_list(value: object) -> list:
    return value if isinstance(value, list) else []
