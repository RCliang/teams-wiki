"""Fixed compile entry point.

discover Feishu folders → extract docx title and body blocks → link docs.
"""

from __future__ import annotations

from dataclasses import dataclass

from teams_wiki.config import WikiConfig
from teams_wiki.discover import discover_folders
from teams_wiki.extract import extract_document
from teams_wiki.graph import build_graph


@dataclass(frozen=True, slots=True)
class CompileResult:
    documents: list[dict]
    graph: dict
    warnings: list[str]

    def to_dict(self) -> dict:
        return {
            "documents": self.documents,
            "graph": self.graph,
            "warnings": self.warnings,
        }


def compile_wiki(config: WikiConfig, client) -> CompileResult:
    """Compile ``config.folders`` with a Feishu client."""

    found, warnings = discover_folders(config.folders, client)
    documents: list[dict] = []
    for doc in found:
        documents.append(
            {
                "id": doc.token,
                "name": doc.name,
                "url": doc.url,
                "folder": doc.folder,
                "parent_token": doc.parent_token,
                "extracted": extract_document(doc, client),
            }
        )
    graph, graph_warnings = build_graph(documents)
    warnings.extend(graph_warnings)
    return CompileResult(documents=documents, graph=graph, warnings=warnings)
