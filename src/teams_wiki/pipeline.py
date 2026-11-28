"""Fixed compile entry point.

discover sources → extract selected content → build the graph.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from teams_wiki.config import ConfigError, WikiConfig
from teams_wiki.discover import discover_sources, document_id
from teams_wiki.extract import extract_text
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


def compile_wiki(config: WikiConfig, root: Path | str) -> CompileResult:
    """Run the fixed pipeline against ``root`` using ``config``."""

    workspace = Path(root).resolve()
    if not workspace.is_dir():
        raise ConfigError([f"workspace root {workspace} is not a directory"])

    files, warnings = discover_sources(config.sources, workspace)
    documents: list[dict] = []
    seen_ids: set[str] = set()
    for source_file in files:
        try:
            text = source_file.absolute.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            warnings.append(f"skipped {source_file.path}: not valid UTF-8")
            continue
        extracted, extract_warnings = extract_text(
            source_file.path, text, config.extraction.select
        )
        warnings.extend(extract_warnings)
        doc_id = document_id(source_file.path)
        if doc_id in seen_ids:
            warnings.append(f"duplicate page id {doc_id!r} from {source_file.path}; skipped")
            continue
        seen_ids.add(doc_id)
        documents.append(
            {
                "id": doc_id,
                "source": source_file.source,
                "path": source_file.path,
                "extracted": extracted,
            }
        )

    graph, graph_warnings = build_graph(documents, config.graph)
    warnings.extend(graph_warnings)
    return CompileResult(documents=documents, graph=graph, warnings=warnings)
