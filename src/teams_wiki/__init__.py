"""Fixed wiki compile pipeline.

Stages always run in the same order: discover sources, extract the
selected content, then build the graph. Team config chooses the
directories, the extractors, and the graph rules. It does not add stages.
"""

from teams_wiki.config import ConfigError, WikiConfig, load_config, parse_config
from teams_wiki.discover import discover_sources
from teams_wiki.errors import WikiError
from teams_wiki.extract import extract_text
from teams_wiki.graph import build_graph
from teams_wiki.pipeline import CompileResult, compile_wiki

__all__ = [
    "CompileResult",
    "ConfigError",
    "WikiConfig",
    "WikiError",
    "build_graph",
    "compile_wiki",
    "discover_sources",
    "extract_text",
    "load_config",
    "parse_config",
]
