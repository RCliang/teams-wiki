"""Build a graph of docx cloud docs.

Each compiled doc is one node. An edge is a link whose target is also a
compiled doc. Links to docs outside the configured folders stay on the
document and do not add nodes.
"""

from __future__ import annotations


def build_graph(documents: list[dict]) -> tuple[dict, list[str]]:
    ordered = sorted(documents, key=lambda document: document["id"])
    by_token = {document["id"]: document for document in ordered}
    warnings: list[str] = []
    nodes = [_node(document) for document in ordered]
    edges: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for document in ordered:
        source = f"docx:{document['id']}"
        for link in _links(document):
            target_token = link["token"]
            if target_token == document["id"]:
                continue
            if target_token not in by_token:
                warnings.append(
                    f"unresolved docx link {target_token!r} in {document['id']}; ignored"
                )
                continue
            edge = {
                "source": source,
                "target": f"docx:{target_token}",
                "kind": "link",
                "via": link["via"],
            }
            key = (edge["source"], edge["target"], edge["via"])
            if key in seen:
                continue
            seen.add(key)
            edges.append(edge)
    edges.sort(key=lambda edge: (edge["source"], edge["target"], edge["via"]))
    return {"nodes": nodes, "edges": edges}, warnings


def _node(document: dict) -> dict:
    extracted = document.get("extracted") or {}
    title = extracted.get("title")
    label = title.strip() if isinstance(title, str) and title.strip() else document["id"]
    return {
        "id": f"docx:{document['id']}",
        "kind": "docx",
        "label": label,
        "token": document["id"],
        "url": document.get("url") or "",
        "folder": document.get("folder") or "",
    }


def _links(document: dict) -> list[dict]:
    links = (document.get("extracted") or {}).get("links")
    if not isinstance(links, list):
        return []
    return [
        link
        for link in links
        if isinstance(link, dict) and isinstance(link.get("token"), str) and link["token"]
        and isinstance(link.get("via"), str)
    ]
